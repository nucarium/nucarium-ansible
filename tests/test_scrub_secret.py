"""scrub-secret, which the tpm role runs on what the Ubuntu installer leaves
on the box: the disk passphrase is gone from every copy, however the file
quotes it, and nothing else changes. The passphrase comes on standard input.
"""

import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "tpm", "files", "scrub-secret")

PASSPHRASE = "correct horse \"battery\" it's \\ stäple"


class ScrubSecret(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.installer = os.path.join(self.root, "var", "log", "installer")
        os.makedirs(os.path.join(self.installer, "curtin-install"))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def scrub(self, *paths, secret=PASSPHRASE):
        return subprocess.run(
            ["python3", SCRIPT, *paths], input=secret.encode(), capture_output=True,
        )

    def test_removes_every_quoted_form_and_nothing_else(self):
        yaml_single = self.write(
            os.path.join(self.installer, "autoinstall-user-data"),
            "storage:\n  layout:\n    password: '%s'\n" % PASSPHRASE.replace("'", "''"),
        )
        as_json = self.write(
            os.path.join(self.installer, "curtin-install", "subiquity-partitioning.conf"),
            json.dumps({"key": PASSPHRASE}) + "\n" + json.dumps({"key": PASSPHRASE}, ensure_ascii=False) + "\n",
        )
        as_repr = self.write(
            os.path.join(self.installer, "subiquity-server-debug.log"),
            "storage %r\n" % {"password": PASSPHRASE},
        )
        cloud = self.write(
            os.path.join(self.root, "var", "lib", "cloud", "instances", "i", "user-data.txt"),
            "password: %s\n" % PASSPHRASE,
        )
        untouched = self.write(os.path.join(self.installer, "installer-journal.txt"), "nothing secret\n")

        run = self.scrub(self.installer, os.path.join(self.root, "var", "lib", "cloud"))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn(PASSPHRASE.encode(), run.stdout)
        changed = set(run.stdout.decode().splitlines())
        self.assertEqual(changed, {yaml_single, as_json, as_repr, cloud})

        for path in changed:
            text = self.read(path)
            self.assertIn("[removed]", text)
            for needle in ("horse", "stäple", "st\\u00e4ple"):
                self.assertNotIn(needle, text, path)
        self.assertEqual(self.read(yaml_single), "storage:\n  layout:\n    password: '[removed]'\n")
        self.assertEqual(self.read(cloud), "password: [removed]\n")
        self.assertEqual(self.read(untouched), "nothing secret\n")

    def test_a_second_run_changes_nothing(self):
        self.write(os.path.join(self.installer, "autoinstall-user-data"), "password: %s\n" % PASSPHRASE)
        self.assertTrue(self.scrub(self.installer).stdout)
        run = self.scrub(self.installer)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, b"")

    def test_does_not_follow_links(self):
        outside = self.write(os.path.join(self.root, "elsewhere", "keep.txt"), "password: %s\n" % PASSPHRASE)
        os.symlink(outside, os.path.join(self.installer, "link.txt"))
        os.symlink(os.path.dirname(outside), os.path.join(self.installer, "linked-folder"))
        run = self.scrub(self.installer)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, b"")
        self.assertEqual(self.read(outside), "password: %s\n" % PASSPHRASE)

    def test_skips_paths_that_are_not_there(self):
        run = self.scrub(os.path.join(self.root, "no-such-folder"), os.path.join(self.root, "no-such.log"))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, b"")

    def test_refuses_an_empty_secret(self):
        path = self.write(os.path.join(self.installer, "a.log"), "abc\n")
        run = self.scrub(self.installer, secret="")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(self.read(path), "abc\n")


if __name__ == "__main__":
    unittest.main()
