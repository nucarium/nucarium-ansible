"""check-keyring, which the playbook runs on a package source's signing key
before apt may trust it: it takes a keyring only when every key in it is
one of the pinned fingerprints.

The keys are made here, in a keyring of the test's own, with gpg.
"""

import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "base", "files", "check-keyring")


class CheckKeyring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.home = os.path.join(cls.tmp.name, "gnupg")
        os.makedirs(cls.home, mode=0o700)
        cls.vendor = cls.make_key("Vendor <vendor@example.com>")
        cls.other = cls.make_key("Someone else <other@example.com>")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def gpg(cls, *args):
        return subprocess.run(
            ["gpg", "--homedir", cls.home, "--batch", "--quiet", *args],
            capture_output=True, check=True,
        ).stdout

    @classmethod
    def make_key(cls, uid):
        cls.gpg("--passphrase", "", "--quick-gen-key", uid, "ed25519", "sign", "never")
        listing = cls.gpg("--with-colons", "--list-keys", uid).decode()
        lines = listing.splitlines()
        pub = next(i for i, line in enumerate(lines) if line.startswith("pub:"))
        return next(line.split(":")[9] for line in lines[pub:] if line.startswith("fpr:"))

    def keyring(self, *fingerprints, armor=False):
        path = os.path.join(self.tmp.name, "-".join(f[:8] for f in fingerprints) + (".asc" if armor else ".gpg"))
        with open(path, "wb") as f:
            f.write(self.gpg(*(["--armor"] if armor else []), "--export", *fingerprints))
        return path

    def check(self, path, *fingerprints):
        return subprocess.run(["sh", SCRIPT, path, *fingerprints], capture_output=True, text=True)

    def test_takes_a_keyring_of_pinned_keys(self):
        run = self.check(self.keyring(self.vendor), self.vendor)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_takes_an_armored_keyring(self):
        run = self.check(self.keyring(self.vendor, armor=True), self.vendor)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_takes_a_keyring_with_fewer_keys_than_pinned(self):
        run = self.check(self.keyring(self.vendor), self.other, self.vendor)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_refuses_a_key_that_is_not_pinned(self):
        run = self.check(self.keyring(self.other), self.vendor)
        self.assertEqual(run.returncode, 1)
        self.assertIn("holds the key %s, which is not one of: %s" % (self.other, self.vendor), run.stderr)

    def test_refuses_a_pinned_key_beside_one_that_is_not(self):
        run = self.check(self.keyring(self.vendor, self.other), self.vendor)
        self.assertEqual(run.returncode, 1)
        self.assertIn(self.other, run.stderr)

    def test_refuses_a_file_with_no_key(self):
        path = os.path.join(self.tmp.name, "page.html")
        with open(path, "w") as f:
            f.write("<html>Not found</html>\n")
        run = self.check(path, self.vendor)
        self.assertEqual(run.returncode, 1)
        self.assertIn("holds no key gpg can read", run.stderr)

    def test_refuses_a_missing_file(self):
        run = self.check(os.path.join(self.tmp.name, "absent.gpg"), self.vendor)
        self.assertEqual(run.returncode, 1)
        self.assertIn("is not there", run.stderr)


if __name__ == "__main__":
    unittest.main()
