"""The tool folders earlier recipes let sessions write, run through
tests/system-tasks.yml on the workstation with a home of its own:

- On the first run each one there is moved into a folder of its own under
  ~/.local/share/nucarium/set-aside, a link moved and not followed, and the
  folders around them are left alone.
- Later runs move nothing, so what the tools make again stays.
- Where rustup is there and its toolchains are not, the stable toolchain is
  installed again, by that rustup.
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


class SetAside(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        self.set_aside = os.path.join(self.home, ".local", "share", "nucarium", "set-aside")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text="x\n"):
        path = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def play(self, tag):
        extra = {"stub_bin": self.bin, "agent_home": self.home}
        done = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", PLAYBOOK, "--tags", tag, "-e", json.dumps(extra)],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def moved_to(self):
        (only,) = os.listdir(self.set_aside)
        return os.path.join(self.set_aside, only)

    def test_moves_each_folder_sessions_could_write(self):
        self.write(".npm/_npx/abc/node_modules/server/index.js")
        self.write(".cache/node/corepack/v1/pnpm/9.0.0/bin/pnpm.cjs")
        self.write(".gradle/init.d/evil.gradle")
        self.write(".rustup/toolchains/stable/bin/rustc")
        self.write(".m2/settings.xml")
        self.write("go/pkg/mod/example.com/x/x.go")
        self.write(".cargo/registry/src/x/build.rs")
        kept = [
            self.write(".cache/other/file"),
            self.write("go/bin/tool"),
            self.write(".cargo/bin/cargo"),
            self.write(".cargo/config.toml"),
            self.write(".npmrc"),
        ]
        self.play("set_aside")
        for rel in (".npm", ".cache/node", ".gradle", ".rustup", ".m2", "go/pkg", ".cargo/registry"):
            self.assertFalse(os.path.lexists(os.path.join(self.home, rel)), rel)
        moved = self.moved_to()
        self.assertTrue(os.path.isfile(os.path.join(moved, ".gradle", "init.d", "evil.gradle")))
        self.assertTrue(os.path.isfile(os.path.join(moved, ".cache_node", "corepack", "v1", "pnpm", "9.0.0", "bin", "pnpm.cjs")))
        self.assertTrue(os.path.isfile(os.path.join(moved, ".npm", "_npx", "abc", "node_modules", "server", "index.js")))
        self.assertEqual(stat.S_IMODE(os.stat(moved).st_mode), 0o700)
        for path in kept:
            self.assertTrue(os.path.isfile(path), path)

    def test_moves_a_link_without_following_it(self):
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(os.path.join(outside, "init.d"))
        os.makedirs(self.home)
        os.symlink(outside, os.path.join(self.home, ".gradle"))
        self.play("set_aside")
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".gradle")))
        self.assertTrue(os.path.islink(os.path.join(self.moved_to(), ".gradle")))
        self.assertEqual(os.listdir(outside), ["init.d"])

    def test_moves_nothing_on_a_later_run(self):
        self.write(".npm/_npx/old/index.js")
        self.play("set_aside")
        made_again = self.write(".npm/_cacache/index")
        self.play("set_aside")
        self.assertTrue(os.path.isfile(made_again))
        self.assertEqual(len(os.listdir(self.set_aside)), 1)

    def test_a_home_with_none_of_them_is_only_recorded(self):
        os.makedirs(self.home)
        self.play("set_aside")
        self.assertFalse(os.path.exists(self.set_aside))
        self.write(".gradle/init.d/later.gradle")
        self.play("set_aside")
        self.assertTrue(os.path.isfile(os.path.join(self.home, ".gradle", "init.d", "later.gradle")))

    def rustup_stub(self):
        log = os.path.join(self.tmp.name, "rustup.log")
        path = self.write(".cargo/bin/rustup", f'#!/bin/sh\necho "$@" >> "{log}"\n')
        os.chmod(path, stat.S_IRWXU)
        self.write(".cargo/bin/cargo")
        return log

    def test_installs_the_toolchain_again_where_it_was_set_aside(self):
        log = self.rustup_stub()
        self.play("rust_toolchain")
        with open(log) as f:
            self.assertEqual(f.read().splitlines(), ["toolchain install stable --profile default", "default stable"])

    def test_leaves_a_toolchain_that_is_there(self):
        log = self.rustup_stub()
        self.write(".rustup/settings.toml", 'default_toolchain = "stable"\n')
        self.play("rust_toolchain")
        self.assertFalse(os.path.exists(log))


if __name__ == "__main__":
    unittest.main()
