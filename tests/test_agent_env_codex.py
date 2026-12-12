"""agent-env-codex, run as a container environment's unit runs it: Codex's
server starts in the nucleus, with remote control on, only once the login is
signed in with ChatGPT, with the environment's variables in its own
environment. Signed out, or signed in with an API key, it waits with no
server running and says how to sign in.

Codex and curl are stand-ins: no network, and no Codex.
"""

import os
import stat
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "agent_servers", "files", "agent-env-codex")

# Codex: `login status` says what the state file holds, on standard error;
# anything else records the folder it was started in and its arguments, and
# its environment beside them.
CODEX = """#!/bin/sh
if [ "$1 $2" = "login status" ]; then
  cat "{state}" >&2
  exit 0
fi
{{ pwd -P; printf '%s\\n' "$@"; }} > "{log}"
env > "{log}.env"
"""

CHATGPT = "Logged in using ChatGPT\n"
SERVER = ["app-server", "--listen", "unix://", "--remote-control"]


class AgentEnvCodex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.tmp.name)
        self.nucleus = os.path.join(root, "workspace")
        os.makedirs(self.nucleus)
        self.bin = os.path.join(root, "bin")
        os.makedirs(self.bin)
        self.state = os.path.join(root, "login")
        self.log = os.path.join(root, "server")
        self.codex = os.path.join(self.bin, "codex")
        self.stub("codex", CODEX.format(state=self.state, log=self.log))
        self.stub("curl", "#!/bin/sh\nexit 0\n")
        # A short wait between looks at the login, where PATH still finds it
        # after /etc/profile.
        self.stub("sleep", "#!/bin/sh\nexec /bin/sleep 0.2\n")
        self.env = dict(
            os.environ,
            PATH=self.bin + os.pathsep + os.environ["PATH"],
            AGENT_SERVER_NAME="main",
            AGENT_SERVER_NUCLEUS=self.nucleus,
            AGENT_SERVER_CODEX=self.codex,
            CODEX_HOME=os.path.join(root, ".codex-main"),
        )
        # No file of variables, unless a test writes one.
        self.variables = os.path.join(root, "variables.sh")
        self.env["AGENT_SERVER_VARIABLES"] = self.variables
        for name in ("AGENT_SERVER_START", "AGENT_SERVER_REPOS", "GITHUB_TOKEN", "GH_TOKEN"):
            self.env.pop(name, None)

    def tearDown(self):
        self.tmp.cleanup()

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, stat.S_IRWXU)

    def login(self, said):
        with open(self.state, "w") as f:
            f.write(said)

    def started(self):
        """The folder the server was started in and its arguments, or None."""
        if not os.path.exists(self.log):
            return None
        with open(self.log) as f:
            lines = f.read().splitlines()
        return lines[0], lines[1:]

    def server_env(self):
        """The environment the server was started with."""
        with open(self.log + ".env") as f:
            return dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)

    def run_script(self):
        return subprocess.run(["bash", SCRIPT], env=self.env, capture_output=True, text=True, timeout=60)

    def waits(self, said):
        """Runs it with a login that says this: no server while it does, and
        one once the login is with ChatGPT. Returns what it printed."""
        self.login(said)
        with subprocess.Popen(["bash", SCRIPT], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as run:
            try:
                time.sleep(1.5)
                self.assertIsNone(run.poll(), "it ended with no ChatGPT login")
                self.assertIsNone(self.started())
                self.login(CHATGPT)
                out, _ = run.communicate(timeout=30)
            finally:
                run.kill()
        self.assertEqual(run.returncode, 0, out)
        return out

    def test_starts_the_server_in_the_nucleus_with_remote_control(self):
        self.login(CHATGPT)
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.started(), (self.nucleus, SERVER))
        self.assertNotIn("not signed in", done.stdout)

    def test_the_server_has_the_environments_variables(self):
        with open(self.variables, "w") as f:
            f.write("# Environment main's variables.\nexport NODE_ENV='development'\nexport GREETING='two words'\n")
        self.env["GITHUB_TOKEN"] = "its-own"
        self.login(CHATGPT)
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.started(), (self.nucleus, SERVER))
        env = self.server_env()
        self.assertEqual(env["NODE_ENV"], "development")
        self.assertEqual(env["GREETING"], "two words")
        self.assertEqual(env["PLAYWRIGHT_BROWSERS_PATH"], "/opt/pw-browsers")
        self.assertEqual(env["GH_TOKEN"], "its-own")

    def test_starts_without_a_file_of_variables(self):
        self.login(CHATGPT)
        done = self.run_script()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.started(), (self.nucleus, SERVER))
        self.assertNotIn("GH_TOKEN", self.server_env())

    def test_starts_no_server_until_the_login_is_signed_in(self):
        out = self.waits("Not logged in\n")
        self.assertEqual(self.started(), (self.nucleus, SERVER))
        self.assertEqual(out.count("podman exec -it agent-env-main codex login --device-auth"), 1)

    def test_starts_no_server_for_a_login_with_an_api_key(self):
        out = self.waits("Logged in using an API key - sk-...\n")
        self.assertEqual(self.started(), (self.nucleus, SERVER))
        self.assertIn("A login with an API key cannot be reached from a phone", out)

    def test_does_not_start_without_the_logins_folder(self):
        env = dict(self.env)
        del env["CODEX_HOME"]
        self.login(CHATGPT)
        done = subprocess.run(["bash", SCRIPT], env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(done.returncode, 0)
        self.assertIsNone(self.started())


if __name__ == "__main__":
    unittest.main()
