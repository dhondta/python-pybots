# -*- coding: UTF-8 -*-
"""Bot for prioritizing vulnerabilities according to their actual risk.

"""
from ._common import read_items
from ...apis import EPSSAPI, KEVAPI, NVDAPI, OSVAPI
from ...apis.security._common import cve_id
from ...core.utils.api import APIError


__all__ = ["VulnBot"]


class VulnBot(object):
    """
    Class for sorting vulnerabilities by actual risk: first those known to be exploited (from the CISA), especially by
     ransomware groups, then by probability of exploitation (EPSS), then by severity (CVSS score from the NVD).

    :param nvd_apikey: API key of the NVD (optional, for getting the CVSS scores faster)
    :param urls:       dictionary of the URL's of the services ("epss", "kev", "nvd", "osv"), for using other servers
    :param kwargs:     JSONBot / API keyword-arguments
    """
    def __init__(self, nvd_apikey=None, urls=None, **kwargs):
        urls = urls or {}
        self.epss = EPSSAPI(url=urls.get('epss'), **kwargs)
        self.kev = KEVAPI(url=urls.get('kev'), **kwargs)
        self.nvd = NVDAPI(nvd_apikey, url=urls.get('nvd'), **kwargs)
        self.osv = OSVAPI(url=urls.get('osv'), **kwargs)
        self.errors = {}
        self._logger = self.nvd._logger

    def __enter__(self):
        return self

    def __exit__(self, *args):
        for api in [self.epss, self.kev, self.nvd, self.osv]:
            api.__exit__(*args)

    def __try(self, name, function, *args):
        """
        Call a service, only recording the error if it fails.
        """
        try:
            return function(*args)
        except APIError as e:
            self._logger.warning("{}: {}".format(name, e))
            self.errors[name] = str(e)

    def __scores(self, entries, details):
        """
        Get the scores of the vulnerabilities from the NVD. This stops at the first failure, not to wait for a service that is
         not available for each vulnerability.
        """
        for e in entries if details else []:
            if e['cve'] is None:
                continue
            try:
                cve = self.nvd.cve(e['cve'])
            except APIError as err:
                if err.code == 404 and e['cve'] in str(err):  # unknown CVE
                    continue
                self._logger.warning("NVD: {}".format(err))
                self.errors['NVD'] = str(err)
                break
            e['cvss'], e['severity'] = _cvss(cve)
            e['summary'] = next((d['value'] for d in cve['descriptions'] if d['lang'] == "en"), e['summary'])

    def __sort(self, entries, details):
        """
        Complete and sort vulnerabilities.
        """
        cves = [e['cve'] for e in entries if e['cve']]
        kev = self.__try("KEV", self.kev.entries, *cves) or {} if cves else {}
        epss = self.__try("EPSS", self.epss.scores, *cves) or {} if cves else {}
        for e in entries:
            k, s = kev.get(e['cve']), epss.get(e['cve'], {})
            e['exploited'] = k is not None
            if k:
                e.update(ransomware=k['knownRansomwareCampaignUse'] == "Known", action=k['requiredAction'],
                         summary=k['shortDescription'])
            e['epss'] = s.get('epss')
        self.__scores(entries, details)
        if cves and "KEV" in self.errors and "EPSS" in self.errors and ("NVD" in self.errors or not details):
            raise APIError("No service responds ({})".format(", ".join(self.errors.values())))
        return sorted(entries, key=lambda e: (not e['exploited'], not e['ransomware'], -(e['epss'] or 0), -(e['cvss'] or 0)))

    def from_file(self, path, details=True):
        """
        Sort the vulnerabilities from a given file.

        :param path:    path to the file with the list of CVE identifiers
        :param details: see from_list
        :return:        list of vulnerabilities, starting with the riskiest
        """
        return self.from_list(*read_items(path), details=details)

    def from_list(self, *cves, details=True):
        """
        Sort the vulnerabilities from the given arguments.

        :param cves:    list of CVE identifiers
        :param details: get the CVSS scores and the summaries from the NVD, which takes one request per vulnerability, limited
                         to 5 per 30 seconds without API key
        :return:        list of vulnerabilities, starting with the riskiest
        """
        self.errors = {}
        return self.__sort([_entry(c, c) for c in dict.fromkeys(map(cve_id, cves))], details)

    def from_packages(self, *packages, ecosystem="PyPI", details=False):
        """
        Find and sort the vulnerabilities of open source packages.

        :param packages:  list of packages with their versions, e.g. "jinja2==2.4.1"
        :param ecosystem: ecosystem of the packages, e.g. PyPI, npm, Go, Maven, crates.io
        :param details:   see from_list
        :return:          list of vulnerabilities, starting with the riskiest
        """
        self.errors, entries, failed = {}, {}, 0
        pairs = [tuple(x.strip() for x in p.partition("==")[::2]) for p in packages]
        for package, (name, version) in zip(packages, pairs):
            if name == "" or version == "":
                raise ValueError("Bad package '{}' (should be 'name==version')".format(package))
        for name, version in dict.fromkeys(pairs):
            label = "{}=={}".format(name, version)
            vulns = self.__try(label, self.osv.package, name, version, ecosystem)
            failed += vulns is None
            for v in vulns or []:
                if v.get('withdrawn'):
                    continue
                cve = next((i for i in [v['id']] + v.get('aliases', []) if i.startswith("CVE-")), None)
                # the same vulnerability can be reported by multiple databases
                e = entries.setdefault(cve or v['id'], _entry(cve or v['id'], cve))
                e['summary'] = e['summary'] or v.get('summary') or v.get('details')
                e['severity'] = e['severity'] or v.get('database_specific', {}).get('severity')
                fixed = e.setdefault('packages', {}).setdefault(label, [])
                fixed.extend(f for f in _fixed(v, name) if f not in fixed)
        if failed > 0 and failed == len(set(pairs)):
            raise APIError("OSV does not respond ({})".format(", ".join(self.errors.values())))
        return self.__sort(list(entries.values()), details)

    def from_requirements(self, path, details=False):
        """
        Find and sort the vulnerabilities of the Python packages listed in a requirements file. Only the pinned packages
         ("name==version") are checked ; a warning is logged for the other ones.

        :param path:    path to the requirements file
        :param details: see from_list
        :return:        list of vulnerabilities, starting with the riskiest
        """
        packages = []
        for line in read_items(path):
            # drop the comments, environment markers, hashes and extras
            requirement = line.split(" #")[0].split(";")[0].split(" --")[0].rstrip("\\").strip()
            name, _, version = requirement.partition("==")
            if version == "" or version.startswith("=") or any(c in version for c in "*,") or name[-1:] in "<>!~":
                if not line.startswith("--hash"):
                    self._logger.warning("Not checked, as its version is not pinned: {}".format(line))
                continue
            packages.append("{}=={}".format(name.split("[")[0].strip(), version.strip()))
        return self.from_packages(*packages, details=details)


def _cvss(cve):
    """
    Get the score and the severity of a vulnerability, using the last version of CVSS and preferably the score from the NVD.
    """
    for version in ["cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"]:
        metrics = sorted(cve.get('metrics', {}).get(version, []), key=lambda m: m.get('type') != "Primary")
        if len(metrics) > 0:
            data = metrics[0]['cvssData']
            return data['baseScore'], data.get('baseSeverity') or metrics[0].get('baseSeverity')
    return None, None


def _entry(id, cve):
    """
    Make the entry of a vulnerability.
    """
    return {'id': id, 'cve': cve, 'exploited': False, 'ransomware': False, 'epss': None, 'cvss': None, 'severity': None,
            'summary': None, 'action': None}


def _fixed(vulnerability, name):
    """
    List the versions of a package that fix a vulnerability.
    """
    return [e['fixed'] for a in vulnerability.get('affected', []) if a.get('package', {}).get('name', "").lower() == name.lower()
            for r in a.get('ranges', []) if r.get('type') != "GIT" for e in r.get('events', []) if 'fixed' in e]
