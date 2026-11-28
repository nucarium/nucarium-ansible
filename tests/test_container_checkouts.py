"""The folder each container environment's nucleate checks new worktrees out
in, <nucleus>/.worktrees/.checkouts, made by the workspace role and run
through tests/system-tasks.yml on the workstation:

- It is made private to the agent user, and one already there keeps what
  it holds.
- .worktrees is the container's to write, so a link may stand in its place.
  The run removes the link and makes the folder; it changes nothing where
  the link points, and makes nothing there.
- It is made before the claude role writes the settings that keep sandboxed
  commands on the host out of it: the sandbox holds only what is there when
  a session starts.
"""

import json
import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
PLAYBOOK = os.path.join(HERE, "system-tasks.yml")


class ContainerCheckouts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        for name in ("closed", "infra"):
            os.makedirs(os.path.join(self.home, f"workspace-{name}", ".worktrees"))

    def tearDown(self):
        self.tmp.cleanup()

    def checkouts(self, name):
        return os.path.join(self.home, f"workspace-{name}", ".worktrees", ".checkouts")

    def play(self):
        extra = {
            "stub_bin": self.tmp.name, "agent_home": self.home,
            "environments": [{"name": "closed"}, {"name": "infra"}],
        }
        done = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", PLAYBOOK, "--tags", "container_checkouts", "-e", json.dumps(extra)],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def assert_private_folder(self, path):
        info = os.lstat(path)
        self.assertTrue(stat.S_ISDIR(info.st_mode), path)
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o700)

    def test_makes_each_one_private(self):
        self.play()
        self.assert_private_folder(self.checkouts("closed"))
        self.assert_private_folder(self.checkouts("infra"))

    def test_keeps_what_one_already_there_holds(self):
        kept = os.path.join(self.checkouts("closed"), "repo", "wt", "file")
        os.makedirs(os.path.dirname(kept))
        with open(kept, "w") as f:
            f.write("x\n")
        self.play()
        self.assertTrue(os.path.isfile(kept))
        self.assert_private_folder(self.checkouts("closed"))

    def test_replaces_a_link_to_a_folder_without_following_it(self):
        victim = os.path.join(self.tmp.name, "victim")
        os.makedirs(victim)
        os.chmod(victim, 0o755)
        os.symlink(victim, self.checkouts("closed"))
        self.play()
        self.assert_private_folder(self.checkouts("closed"))
        self.assertEqual(stat.S_IMODE(os.stat(victim).st_mode), 0o755)

    def test_replaces_a_link_to_nothing_without_making_it(self):
        missing = os.path.join(self.tmp.name, "made", "deep")
        os.symlink(missing, self.checkouts("infra"))
        self.play()
        self.assert_private_folder(self.checkouts("infra"))
        self.assertFalse(os.path.lexists(os.path.join(self.tmp.name, "made")))

    def test_made_before_the_settings_that_deny_it(self):
        listed = subprocess.run(
            ["ansible-playbook", "site.yml", "--list-tasks", "--tags", "claude,workspace"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)
        names = [line.split("\t")[0].strip() for line in listed.stdout.splitlines()]
        made = [i for i, name in enumerate(names) if name.endswith("Create the folder each container environment's nucleate checks new worktrees out in")]
        settings = names.index("claude : Install each login's settings (sandbox, update channel, deny rules, hooks)")
        self.assertTrue(made)
        self.assertLess(max(made), settings)


if __name__ == "__main__":
    unittest.main()
