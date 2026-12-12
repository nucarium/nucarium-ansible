"""agent-env-alive, which nucleated runs inside a container environment
whose agent is Codex to ask whether its server is running: yes only while
the process in the server's tmux pane, or a child of it, was started with
the word Codex's server is started with, as an argument of its own. The
script that waits for the login to be signed in is not the server.

tmux is a stand-in that names the pane's process. Needs /proc, so Linux.
"""

import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "agent_servers", "files", "agent-env-alive")
IDLE = "import time; time.sleep(60)"


@unittest.skipUnless(os.path.exists("/proc/self/cmdline"), "needs /proc")
class AgentEnvAlive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)
        self.pane = os.path.join(self.tmp.name, "pane")
        # Answers only for the environment's own socket and session.
        self.stub("tmux", '#!/bin/sh\n[ "$1 $2" = "-L agent-main" ] && [ "$3" = display-message ] && [ "$6" = main ] && [ -r "%s" ] && cat "%s"\n' % (self.pane, self.pane))
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], AGENT_SERVER_NAME="main", AGENT_SERVER_AGENT="codex")
        self.running = []

    def tearDown(self):
        for run in self.running:
            run.kill()
            run.wait()
        self.tmp.cleanup()

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, stat.S_IRWXU)

    def in_pane(self, argv):
        """Starts a process and makes it the pane's."""
        run = subprocess.Popen(argv)
        self.running.append(run)
        with open(self.pane, "w") as f:
            f.write("%d\n" % run.pid)
        time.sleep(0.5)
        return run

    def alive(self, **env):
        done = subprocess.run(["bash", SCRIPT], env=dict(self.env, **env), capture_output=True, text=True)
        self.assertEqual(done.stdout + done.stderr, "")
        return done.returncode

    def test_alive_when_the_pane_is_the_server(self):
        self.in_pane([sys.executable, "-c", IDLE, "app-server", "--listen", "unix://"])
        self.assertEqual(self.alive(), 0)

    def test_alive_when_the_server_is_a_child_of_the_pane(self):
        self.in_pane(["sh", "-c", '"$0" -c "$1" app-server & wait', sys.executable, IDLE])
        self.assertEqual(self.alive(), 0)

    def test_down_while_the_pane_only_waits_to_start_it(self):
        # The word is in the waiting script's text, and in no argument of
        # its own or of its child.
        self.in_pane(["sh", "-c", 'sleep 60; echo "codex app-server"'])
        self.assertEqual(self.alive(), 1)

    def test_down_with_no_pane(self):
        self.assertEqual(self.alive(), 1)

    def test_down_when_the_pane_has_gone(self):
        run = self.in_pane([sys.executable, "-c", IDLE, "app-server"])
        run.kill()
        run.wait()
        self.assertEqual(self.alive(), 1)

    def test_down_for_an_agent_it_has_no_word_for(self):
        self.in_pane([sys.executable, "-c", IDLE, "app-server"])
        self.assertEqual(self.alive(AGENT_SERVER_AGENT="claude-code"), 1)


if __name__ == "__main__":
    unittest.main()
