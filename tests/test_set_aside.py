"""The tool folders earlier recipes let sessions write, run through
tests/system-tasks.yml on the workstation with a home of its own:

- On the first run each one there is moved into a folder of its own under
  ~/.local/share/nucarium/set-aside, a link moved and not followed, and the
  folders around them are left alone.
- The record that they were set aside is written once the new sandbox
  settings are (the claude role, after the toolchain role in site.yml), and
  only in a run that set them aside. Until then each run sets them aside
  again; after it, runs move nothing, so what the tools make again stays.
- While an agent server runs on the host, or a claude the agent user
  started there by hand, the run stops before moving anything: a session
  keeps the sandbox settings it started with. Sessions in a container
  environment's container, and other users' processes, do not stop it.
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
RECORD = os.path.join(".local", "share", "nucarium", "tool-folders-set-aside")
BOTH = "set_aside,set_aside_record"


class SetAside(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        self.set_aside = os.path.join(self.home, ".local", "share", "nucarium", "set-aside")
        # The agent user's runtime folder, with its user manager's bus, and
        # a systemctl that lists the units in self.units as running.
        self.runtime = os.path.join(self.tmp.name, "run")
        os.makedirs(self.runtime)
        with open(os.path.join(self.runtime, "bus"), "w"):
            pass
        self.units = os.path.join(self.tmp.name, "units")
        self.systemctl_log = os.path.join(self.tmp.name, "systemctl.log")
        systemctl = os.path.join(self.bin, "systemctl")
        with open(systemctl, "w") as f:
            f.write(
                "#!/bin/sh\n"
                f'echo "$XDG_RUNTIME_DIR $*" >> "{self.systemctl_log}"\n'
                f'[ -f "{self.units}" ] && cat "{self.units}"\n'
                "exit 0\n"
            )
        os.chmod(systemctl, stat.S_IRWXU)
        # The processes the run finds, as /proc shows them.
        self.proc = os.path.join(self.tmp.name, "proc")
        os.makedirs(self.proc)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text="x\n"):
        path = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def play(self, tag, ok=True):
        extra = {
            "stub_bin": self.bin, "agent_home": self.home, "agent_uid": "1000",
            "toolchain_set_aside_runtime_dir": self.runtime,
            "toolchain_set_aside_proc": self.proc,
        }
        done = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", PLAYBOOK, "--tags", tag, "-e", json.dumps(extra)],
            cwd=ROOT, capture_output=True, text=True,
        )
        if ok:
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        else:
            self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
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
        self.play(BOTH)
        self.assertTrue(os.path.isfile(os.path.join(self.home, RECORD)))
        made_again = self.write(".npm/_cacache/index")
        self.play(BOTH)
        self.assertTrue(os.path.isfile(made_again))
        self.assertEqual(len(os.listdir(self.set_aside)), 1)

    def test_a_home_with_none_of_them_is_only_recorded(self):
        os.makedirs(self.home)
        self.play(BOTH)
        self.assertFalse(os.path.exists(self.set_aside))
        self.write(".gradle/init.d/later.gradle")
        self.play(BOTH)
        self.assertTrue(os.path.isfile(os.path.join(self.home, ".gradle", "init.d", "later.gradle")))

    def test_sets_them_aside_again_until_the_record_is_written(self):
        self.write(".rustup/toolchains/stable/bin/rustc")
        self.play("set_aside")
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))
        self.write(".rustup/toolchains/stable/bin/cargo")
        self.play("set_aside")
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".rustup")))
        self.assertEqual(len(os.listdir(self.set_aside)), 2)

    def test_writes_no_record_in_a_run_that_did_not_set_them_aside(self):
        self.write(".gradle/init.d/evil.gradle")
        self.play("set_aside_record")
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))
        self.play(BOTH)
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".gradle")))

    def test_stops_while_an_agent_server_runs_on_the_host(self):
        planted = self.write(".rustup/toolchains/stable/bin/cargo")
        with open(self.units, "w") as f:
            f.write("agent-server@main.service loaded active running Agent server main\n")
        done = self.play(BOTH, ok=False)
        self.assertIn("agent-server@main.service", done.stdout + done.stderr)
        self.assertTrue(os.path.isfile(planted))
        self.assertFalse(os.path.exists(self.set_aside))
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))
        with open(self.systemctl_log) as f:
            self.assertEqual(f.read().split()[0], self.runtime)
        os.remove(self.units)
        self.play(BOTH)
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".rustup")))

    def process(self, pid, cgroup, uid="1000", comm="claude", argv=("claude", "--resume")):
        d = os.path.join(self.proc, str(pid))
        os.makedirs(d)
        with open(os.path.join(d, "comm"), "w") as f:
            f.write(comm + "\n")
        with open(os.path.join(d, "cmdline"), "w") as f:
            f.write("\0".join(argv) + "\0")
        with open(os.path.join(d, "status"), "w") as f:
            f.write(f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\nGid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
        with open(os.path.join(d, "cgroup"), "w") as f:
            f.write(f"0::{cgroup}\n")

    def test_stops_while_a_session_started_by_hand_runs_on_the_host(self):
        planted = self.write(".rustup/toolchains/stable/bin/cargo")
        self.process(4242, "/user.slice/user-1000.slice/session-3.scope")
        done = self.play(BOTH, ok=False)
        self.assertIn("4242", done.stdout + done.stderr)
        self.assertTrue(os.path.isfile(planted))
        self.assertFalse(os.path.exists(self.set_aside))
        self.assertFalse(os.path.exists(os.path.join(self.home, RECORD)))

    def test_knows_claude_by_the_program_it_was_started_as(self):
        self.write(".m2/settings.xml")
        self.process(4243, "/user.slice/user-1000.slice/user@1000.service/app.slice/tmux-spawn-1.scope",
                     comm="2.1.331", argv=("/home/agent/.local/bin/claude",))
        done = self.play(BOTH, ok=False)
        self.assertIn("4243", done.stdout + done.stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.home, ".m2")))

    def test_names_the_agent_server_a_session_runs_in(self):
        self.write(".m2/settings.xml")
        os.remove(os.path.join(self.runtime, "bus"))
        self.process(4244, "/user.slice/user-1000.slice/user@1000.service/agents.slice/agent-server@main.service")
        done = self.play(BOTH, ok=False)
        self.assertIn("agent-server@main.service", done.stdout + done.stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.home, ".m2")))

    def test_takes_a_claude_in_tmux_as_the_running_agent_servers(self):
        self.write(".m2/settings.xml")
        with open(self.units, "w") as f:
            f.write("agent-server@main.service loaded active running Agent server main\n")
        self.process(4245, "/user.slice/user-1000.slice/user@1000.service/app.slice/tmux-spawn-7.scope")
        done = self.play(BOTH, ok=False)
        self.assertIn("agent-server@main.service", done.stdout + done.stderr)
        self.assertNotIn("by hand", done.stdout + done.stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.home, ".m2")))

    def test_goes_on_past_sessions_in_containers_and_other_users_processes(self):
        self.write(".m2/settings.xml")
        self.process(5001, "/user.slice/user-1000.slice/user@1000.service/app.slice/agent-env-closed.service/libpod-payload-0123abcd")
        self.process(5002, "/user.slice/user-1001.slice/session-9.scope", uid="1001")
        self.process(5003, "/user.slice/user-1000.slice/session-3.scope", comm="bash", argv=("bash",))
        self.play(BOTH)
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".m2")))

    def test_asks_a_user_manager_reached_through_its_private_socket(self):
        os.remove(os.path.join(self.runtime, "bus"))
        os.makedirs(os.path.join(self.runtime, "systemd"))
        with open(os.path.join(self.runtime, "systemd", "private"), "w"):
            pass
        with open(self.units, "w") as f:
            f.write("agent-server@main.service loaded activating start Agent server main\n")
        done = self.play(BOTH, ok=False)
        self.assertIn("agent-server@main.service", done.stdout + done.stderr)

    def test_asks_no_user_manager_that_is_not_running(self):
        self.write(".m2/settings.xml")
        os.remove(os.path.join(self.runtime, "bus"))
        self.play(BOTH)
        self.assertFalse(os.path.exists(self.systemctl_log))
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".m2")))

    def test_the_record_follows_the_new_sandbox_settings(self):
        listed = subprocess.run(
            ["ansible-playbook", "site.yml", "--list-tasks", "--tags", "toolchain,claude"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)
        names = [line.split("\t")[0].strip() for line in listed.stdout.splitlines()]
        moved = names.index("toolchain : Move each one there")
        settings = names.index("claude : Install each login's settings (sandbox, update channel, deny rules, hooks)")
        recorded = names.index("claude : Record that the tool folders were set aside")
        self.assertLess(moved, settings)
        self.assertLess(settings, recorded)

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
