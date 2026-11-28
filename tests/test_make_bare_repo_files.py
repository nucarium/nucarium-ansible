"""make-bare-repo-files, as the workspace role runs it on the host's nucleus:
in each bare repository it makes the files and folders sandboxed commands
may not write, replacing a link, a hard link or one of the wrong kind (but
stopping on such a config rather than lose it), and never follows a link out
of the repositories folder.
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "workspace", "files", "make-bare-repo-files")
WANTED = ["hooks=directory", "config=kept-file", "FETCH_HEAD=file"]


class MakeBareRepoFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repos = os.path.join(self.tmp.name, ".repos")
        self.outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(self.outside)
        self.target = os.path.join(self.outside, "bashrc")
        self.write(self.target, "keep me\n")

    def tearDown(self):
        for folder, _, _ in os.walk(self.tmp.name):
            os.chmod(folder, 0o755)
        self.tmp.cleanup()

    def write(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def repo(self, rel, fetch_head=False):
        path = os.path.join(self.repos, rel)
        os.makedirs(os.path.join(path, "hooks"))
        self.write(os.path.join(path, "config"), "[core]\n\tbare = true\n")
        if fetch_head:
            self.write(os.path.join(path, "FETCH_HEAD"), "abc\t\tbranch 'main'\n")
        return path

    def run_script(self, *wanted):
        return subprocess.run(
            [sys.executable, SCRIPT, self.repos, *(wanted or WANTED)], capture_output=True, text=True,
        )

    def assert_plain_file(self, path):
        self.assertFalse(os.path.islink(path), path)
        self.assertTrue(os.path.isfile(path), path)
        self.assertEqual(os.stat(path).st_nlink, 1, path)

    def test_makes_a_missing_fetch_head_in_every_layout(self):
        flat = self.repo("web.git")
        owned = self.repo("octo/api.git")
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), ["octo/api.git/FETCH_HEAD", "web.git/FETCH_HEAD"])
        for repo in (flat, owned):
            self.assert_plain_file(os.path.join(repo, "FETCH_HEAD"))
            self.assertEqual(self.read(os.path.join(repo, "FETCH_HEAD")), "")

    def test_keeps_what_is_already_in_place(self):
        repo = self.repo("octo/api.git", fetch_head=True)
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(self.read(os.path.join(repo, "FETCH_HEAD")), "abc\t\tbranch 'main'\n")
        self.assertEqual(self.read(os.path.join(repo, "config")), "[core]\n\tbare = true\n")
        self.assertEqual(self.run_script().stdout, "")

    def test_replaces_a_link_without_following_it(self):
        repo = self.repo("octo/api.git")
        os.symlink(self.target, os.path.join(repo, "FETCH_HEAD"))
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_plain_file(os.path.join(repo, "FETCH_HEAD"))
        self.assertEqual(self.read(self.target), "keep me\n")

    def test_replaces_a_hard_link(self):
        repo = self.repo("web.git")
        os.link(self.target, os.path.join(repo, "FETCH_HEAD"))
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_plain_file(os.path.join(repo, "FETCH_HEAD"))
        self.assertEqual(self.read(self.target), "keep me\n")
        self.assertEqual(os.stat(self.target).st_nlink, 1)

    def test_replaces_one_of_the_wrong_kind(self):
        repo = self.repo("web.git")
        os.makedirs(os.path.join(repo, "FETCH_HEAD", "inside"))
        os.rmdir(os.path.join(repo, "hooks"))
        self.write(os.path.join(repo, "hooks"), "not a folder\n")
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_plain_file(os.path.join(repo, "FETCH_HEAD"))
        self.assertTrue(os.path.isdir(os.path.join(repo, "hooks")))
        self.assertFalse(os.path.islink(os.path.join(repo, "hooks")))

    def test_replaces_hooks_that_are_a_link_and_leaves_the_target(self):
        repo = self.repo("web.git")
        os.rmdir(os.path.join(repo, "hooks"))
        planted = os.path.join(self.outside, "hooks")
        os.makedirs(planted)
        self.write(os.path.join(planted, "post-merge"), "#!/bin/sh\n")
        os.symlink(planted, os.path.join(repo, "hooks"))
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(os.path.isdir(os.path.join(repo, "hooks")))
        self.assertFalse(os.path.islink(os.path.join(repo, "hooks")))
        self.assertEqual(os.listdir(os.path.join(repo, "hooks")), [])
        self.assertEqual(os.listdir(planted), ["post-merge"])

    def test_makes_a_missing_config(self):
        repo = self.repo("web.git", fetch_head=True)
        os.unlink(os.path.join(repo, "config"))
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "web.git/config\n")
        self.assert_plain_file(os.path.join(repo, "config"))

    def test_stops_on_a_config_with_a_second_name_and_keeps_it(self):
        repo = self.repo("octo/api.git")
        config = os.path.join(repo, "config")
        snapshot = os.path.join(self.outside, "snap-config")
        os.link(config, snapshot)
        done = self.run_script()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("octo/api.git/config", done.stderr)
        self.assertEqual(self.read(config), "[core]\n\tbare = true\n")
        self.assertEqual(os.stat(config).st_nlink, 2)

    def test_stops_on_a_config_that_is_a_link_and_leaves_both(self):
        repo = self.repo("web.git")
        config = os.path.join(repo, "config")
        os.unlink(config)
        os.symlink(self.target, config)
        other = self.repo("octo/api.git")
        done = self.run_script()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("web.git/config", done.stderr)
        self.assertTrue(os.path.islink(config))
        self.assertEqual(self.read(self.target), "keep me\n")
        # The other repositories are still seen to.
        self.assert_plain_file(os.path.join(other, "FETCH_HEAD"))

    def test_stops_on_a_repository_it_cannot_open(self):
        repo = self.repo("octo/api.git")
        os.chmod(repo, 0)
        done = self.run_script()
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("octo/api.git", done.stderr)

    def test_leaves_a_repository_or_owner_folder_that_is_a_link(self):
        elsewhere = os.path.join(self.outside, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "x.git"))
        os.makedirs(os.path.join(self.outside, "y.git"))
        os.makedirs(self.repos)
        os.symlink(elsewhere, os.path.join(self.repos, "octo"))
        os.symlink(os.path.join(self.outside, "y.git"), os.path.join(self.repos, "y.git"))
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(os.listdir(os.path.join(elsewhere, "x.git")), [])
        self.assertEqual(os.listdir(os.path.join(self.outside, "y.git")), [])

    def test_refuses_a_repositories_folder_that_is_a_link(self):
        self.repo("web.git")
        moved = os.path.join(self.tmp.name, "moved")
        os.rename(self.repos, moved)
        os.symlink(moved, self.repos)
        done = self.run_script()
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(moved, "web.git", "FETCH_HEAD")))

    def test_refuses_a_name_that_is_not_one(self):
        self.repo("web.git")
        for spec in ("../x=file", "FETCH_HEAD=link", "=file", "hooks"):
            with self.subTest(spec=spec):
                done = self.run_script(spec)
                self.assertNotEqual(done.returncode, 0)
                self.assertFalse(os.path.exists(os.path.join(self.repos, "web.git", "FETCH_HEAD")))


if __name__ == "__main__":
    unittest.main()
