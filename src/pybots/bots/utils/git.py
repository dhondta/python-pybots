#!/usr/bin/env python
# -*- coding: UTF-8 -*-
"""Bot client dedicated to Git repository recovery.

"""
import os
import re
import zlib
from collections import deque
from tinyscript.helpers import ensure_str, execute

from ...core.protocols.http import HTTPBot


__all__ = ["GitRecoveryBot"]

FOLDERS = [
    "branches",
    "hooks",
    "info",
    "logs",
    "logs/refs",
    "logs/refs/heads",
    "logs/refs/remotes",
    "logs/refs/remotes/origin",
    "objects",
    "refs",
    "refs/heads",
    "refs/remotes",
    "refs/remotes/origin",
]
KNOWN_FILES = [
    "HEAD",
    "FETCH_HEAD",
    "ORIG_HEAD",
    "config",
    "description",
    "COMMIT_EDITMSG",
    "index",
    "packed-refs",
    "smartgit.config",
    "hooks/applypatch-msg",
    "hooks/commit-msg",
    "hooks/update",
    "hooks/post-update",
    "hooks/pre-applypatch",
    "hooks/pre-commit",
    "hooks/prepare-commit-msg",
    "hooks/pre-push",
    "hooks/pre-rebase",
    "info/exclude",
    "logs/HEAD",
    "logs/refs/heads/{{branch}}",
    "logs/refs/remotes/origin/HEAD",
    "logs/refs/remotes/origin/{{branch}}",
    "refs/heads/{{branch}}",
    "refs/remotes/origin/HEAD",
    "refs/remotes/origin/{{branch}}",
]


# the configuration comes from the remote host and can define commands that Git executes (i.e. core.fsmonitor or filters)
#  ; it is thus saved with another name so that Git never uses it
REMOTE_CONFIG = "config.remote"
# take the file names literally (by default, Git considers "*" or a leading ":" as patterns)
GIT = ["git", "--literal-pathspecs"]
LOCAL_CONFIG = "[core]\n\trepositoryformatversion = 0\n\tfilemode = true\n\tbare = false\n"


class GitRecoveryBot(HTTPBot):
    """
    GitRecoveryBot class for recovering a Git repository from a given URL. It is recovered in the current directory,
     which must not already be a Git repository, except if this comes from a previous execution of this bot.
    
    NB: The remote configuration is saved to .git/config.remote and is NOT used, as it could make Git execute commands.
    
    Example:
    
        >>> from pybots import GitRecoveryBot
        >>> with GitRecoveryBot("http://www.example.com/git/repo/") as bot:
            bot.checkout()
    """
    def __init__(self, *args, **kwargs):
        super(GitRecoveryBot, self).__init__(*args, **kwargs)
        self.commits = []
        self.files = []
        self.__seen = {False: set(), True: set()}
        # check if git is installed
        try:
            execute("git --version")
            self.__git_installed = True
        except OSError:
            self.__git_installed = False
            self.logger.warning("Git not installed, some functions won't work")
        self._root = self._parsed.path.rstrip("/") + "/.git/"
        # prepare the folder structure
        marker = os.path.join(".git", "pybots")
        if os.path.exists(".git") and not os.path.exists(marker):
            raise ValueError("The current directory already contains a Git repository")
        for f in FOLDERS:
            os.makedirs(os.path.join(".git", f), exist_ok=True)
        with open(marker, 'w') as f:
            f.write(self.url)
        with open(os.path.join(".git", "config"), 'w') as f:
            f.write(LOCAL_CONFIG)
    
    def __checkout_branch(self, branch):
        """
        Checkout the given branch.
        
        :param branch: branch name
        """
        done, out, err = self.__git("checkout", branch)
        if not done:
            self.logger.error("Checkout failed:\n" + ensure_str(err))
            return
        self.logger.info("Checkout:\n" + ensure_str(out))
        # the downloaded index makes Git consider the files as deleted ; get the list with "-z", as it otherwise quotes
        #  the special characters
        out, _ = execute(GIT + ["diff", "--name-only", "-z", "HEAD"])
        files = [f for f in os.fsdecode(out).split("\0") if f != ""]
        self.files.extend(f for f in files if f not in self.files)
        # recover the files together ; if this fails, retry one by one so that only the unrecoverable ones are missing
        for i in range(0, len(files), 100):
            chunk = files[i:i+100]
            _, err = execute(GIT + ["checkout", "HEAD", "--"] + chunk)
            for fp in (chunk if b"error:" in err or b"fatal:" in err else []):
                self.__recover_source(fp)
    
    def __extract_commits(self, *outputs):
        """
        Extract commits from a given output and fetch them.

        :param outputs: output texts, e.g. the content of .git/logs/HEAD
        """
        for output in outputs:
            self.__fetch_objects(*re.findall(r"[0-9a-f]{40}", str(output), re.I))
    
    def __fetch_file(self, fp, commit=False):
        """
        Fetch .git files, unless they were already downloaded.

        :param fp:     file path (without prepended ".git") or hash of a Git object
        :param commit: whether the file is a Git object (i.e. a commit) or not
        :return:       whether the file is available
        """
        sha1 = fp
        if commit:
            fp = "objects/{}/{}".format(fp[:2], fp[2:])
        dest = os.path.join(".git", REMOTE_CONFIG if fp == "config" else fp)
        if os.path.exists(dest):
            self.logger.debug("{} skipped".format(fp))
            return True
        self.logger.debug("Fetching {}".format(fp))
        self.get(self._root + fp, stream=True)
        if self.response is None:
            return False
        with self.response as r:
            if r.status_code == 200:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                content = r.content  # get everything first, in order not to leave a partial file if this fails
                with open(dest, 'wb') as f:
                    f.write(content)
                if commit:
                    self.commits.append(sha1)
                return True
            elif r.status_code == 403:
                self.logger.warning(fp)
        return False
    
    def __fetch_objects(self, *hashes, deep=False):
        """
        Fetch Git objects and those that they refer to, that is, the parents and the root tree of a commit.
        
        :param hashes: hashes of the objects
        :param deep:   fetch the whole content of the trees, but not the parents of the commits
        """
        # NB: this is not recursive as the history can be longer than the recursion limit of Python
        queue, seen = deque(hashes), self.__seen[deep]
        while len(queue) > 0:
            sha1 = queue.popleft().lower()
            if sha1 in seen or sha1.strip("0") == "":  # e.g. in the logs, the first commit comes after a null hash
                continue
            seen.add(sha1)
            if not self.__fetch_file(sha1, True):
                continue
            try:
                queue.extend(self.__references(sha1, deep))
            except (OSError, ValueError, zlib.error):
                self.logger.warning("Parsing '{}' failed".format(sha1))
    
    def __fetch_commits(self, branch):
        """
        Fetching commits from known files.
        """
        try:
            with open(".git/logs/HEAD") as f:
                self.__extract_commits(f.read())
        except IOError:
            self.logger.warning("Could not extract commits from logs/HEAD")
        try:
            with open(".git/refs/heads/%s" % branch) as f:
                # NB: this comes from the remote host and is used in file paths, hence only accept a hash
                head = re.findall(r"^[0-9a-f]{40}$", f.read().strip(), re.I)
            self.__fetch_objects(*head)
            # Git only reports the missing objects one by one, hence get all those of the last revision beforehand
            self.__fetch_objects(*head, deep=True)
        except IOError:
            self.logger.warning("Could not extract commits from refs/heads/%s" % branch)
    
    def __fetch_files(self, branch):
        """
        Fetch known files.
        """
        for fp in KNOWN_FILES:
            fp = fp.replace("{{branch}}", branch)
            self.__fetch_file(fp)
    
    def __git(self, *args):
        """
        Execute a Git command, fetching the missing objects as long as this makes progress.
        
        :param args: arguments of the command
        :return:     whether the command succeeded, standard output, standard error
        """
        while True:
            self.logger.debug("Executing 'git {}'".format(" ".join(args)))
            out, err = execute(GIT + list(args))
            if b"error:" not in err and b"fatal:" not in err:
                return True, out, err
            n = len(self.commits)
            self.__extract_commits(out, err)
            if len(self.commits) == n:
                return False, out, err
    
    def __recover_source(self, fp):
        """
        Git file recovery function, getting the last version of the file.

        :param fp: file path
        """
        if self.__git("checkout", "HEAD", "--", fp)[0]:
            self.logger.info("Successfully recovered {}".format(fp))
        else:
            self.logger.error("Could not recover {}".format(fp))
    
    @staticmethod
    def __references(sha1, deep=False):
        """
        List the hashes that a downloaded Git object refers to.
        
        :param sha1: hash of the object
        :param deep: list the entries of a tree and, for a commit, only its tree
        """
        with open(os.path.join(".git", "objects", sha1[:2], sha1[2:]), 'rb') as f:
            header, _, content = zlib.decompress(f.read()).partition(b"\0")
        kind, refs = header.split(b" ")[0], []
        if kind in [b"commit", b"tag"]:
            for line in content.partition(b"\n\n")[0].split(b"\n"):
                name, _, value = line.partition(b" ")
                if name in [b"object", b"tree"] or name == b"parent" and not deep:
                    refs.append(value.decode())
        elif kind == b"tree" and deep:
            while len(content) > 0:  # each entry is formatted as "[mode] [name]\0[20-bytes hash]"
                entry, _, content = content.partition(b"\0")
                if not entry.startswith(b"160000 "):  # submodule, whose commits are in another repository
                    refs.append(content[:20].hex())
                content = content[20:]
        return refs
    
    def __valid_branch(self, branch):
        """
        Validate if a given branch name exists.
        
        :param branch: branch name
        """
        self.head(self._root + "refs/heads/" + branch)
        return self.response is not None and self.response.status_code == 200
    
    def checkout(self, branch="main"):
        """
        Git repository file enumeration function.

        :param branch: repository branch to be enumerated
        """
        if not self.__git_installed:
            return
        # this name is used in file paths and Git commands
        if branch.startswith("-") or ".." in branch or not re.match(r"^[\w./-]+$", branch):
            raise ValueError("Bad branch name")
        if not self.__valid_branch(branch):
            self.logger.error("Branch '{}' not found".format(branch))
            return
        # retrieve existing .git files and commits
        self.__fetch_files(branch)
        self.__fetch_commits(branch)
        # now try to checkout and recursively download files
        self.__checkout_branch(branch)

