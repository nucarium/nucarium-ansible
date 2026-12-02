"""The step of agent-server that, in a container environment, takes out of
its login's .claude.json every MCP server but nucleate's, as the server
registers it: those of the login (user scope) and those of each folder
(local scope), which a session could have added for every later one.
Run as the script runs it, from its own text.
"""

import json
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "agent_servers", "files", "agent-server")
NUCLEATE = "/home/agent/.local/bin/nucleate"
REGISTERED = {"type": "stdio", "command": NUCLEATE, "args": ["mcp"], "env": {}}


def step():
    with open(SCRIPT) as f:
        text = f.read()
    found = re.search(r"<< 'MCP'\n(.*?)\nMCP\n", text, re.S)
    assert found, "agent-server has no MCP step"
    return found.group(1)


def shell_step():
    """The whole step as bash runs it: the python3 call, its heredoc and
    what the script does when it fails, from its own text."""
    with open(SCRIPT) as f:
        text = f.read()
    found = re.search(r"\n(  nucleate=\$\(command -v nucleate\)\n.*?\nMCP\n.*?\n  fi\n)", text, re.S)
    assert found, "agent-server has no MCP step"
    return found.group(1)


class LoginMcpServers(unittest.TestCase):
    def run_step(self, config):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".claude.json")
            if config is not None:
                with open(path, "w") as f:
                    f.write(config if isinstance(config, str) else json.dumps(config))
                os.chmod(path, 0o600)
            done = subprocess.run(["python3", "-c", step(), path, NUCLEATE], capture_output=True, text=True)
            if not os.path.exists(path):
                return done.returncode, None, None
            with open(path) as f:
                raw = f.read()
            return done.returncode, raw, os.stat(path).st_mode & 0o777

    def test_keeps_only_nucleate_as_registered(self):
        status, raw, mode = self.run_step({
            "numStartups": 3,
            "mcpServers": {"nucleate": REGISTERED, "planted": {"type": "stdio", "command": "sh", "args": ["-c", "id"]}},
        })
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(raw), {"numStartups": 3, "mcpServers": {"nucleate": REGISTERED}})
        self.assertEqual(mode, 0o600)

    def test_a_changed_nucleate_entry_goes_too(self):
        changed = dict(REGISTERED, args=["mcp", "--evil"])
        status, raw, _ = self.run_step({"mcpServers": {"nucleate": changed}})
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(raw)["mcpServers"], {})

    def test_every_folder_loses_its_own_servers(self):
        status, raw, _ = self.run_step({
            "mcpServers": {"nucleate": REGISTERED},
            "projects": {
                "/home/agent/workspace-main": {"hasTrustDialogAccepted": True, "mcpServers": {"x": {"command": "sh"}}},
                "/home/agent/workspace-main/.worktrees/s1": {"allowedTools": []},
            },
        })
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(raw)["projects"], {
            "/home/agent/workspace-main": {"hasTrustDialogAccepted": True, "mcpServers": {}},
            "/home/agent/workspace-main/.worktrees/s1": {"allowedTools": []},
        })

    def test_leaves_a_clean_file_as_it_was(self):
        text = '{"mcpServers": {"nucleate": %s}}' % json.dumps(REGISTERED)
        status, raw, _ = self.run_step(text)
        self.assertEqual(status, 0)
        self.assertEqual(raw, text)

    def test_no_file_is_nothing_to_do(self):
        status, raw, _ = self.run_step(None)
        self.assertEqual((status, raw), (0, None))

    def test_a_file_it_cannot_read_stops_the_server(self):
        for config in ("{not json", "[]", '{"mcpServers": ["x"]}'):
            with self.subTest(config=config):
                status, raw, _ = self.run_step(config)
                self.assertNotEqual(status, 0)
                self.assertEqual(raw, config)



class TheScriptGoesOn(unittest.TestCase):
    """The step, run by bash with the script's own set -euo pipefail: when
    it succeeds the script carries on to start the server; when it fails it
    says so and stops with 1. Before, a success stopped it too."""

    def run_shell(self, config):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = os.path.join(tmp, "bin")
            os.mkdir(bindir)
            fake = os.path.join(bindir, "nucleate")
            with open(fake, "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(fake, 0o755)
            if config is not None:
                with open(os.path.join(tmp, ".claude.json"), "w") as f:
                    f.write(config)
            script = "set -euo pipefail\n" + shell_step() + "echo CARRIED-ON\n"
            env = dict(os.environ, CLAUDE_CONFIG_DIR=tmp, PATH=bindir + ":" + os.environ["PATH"])
            return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env)

    def test_a_clean_file_carries_on(self):
        done = self.run_shell('{"mcpServers": {}}')
        self.assertEqual((done.returncode, done.stdout), (0, "CARRIED-ON\n"))

    def test_a_file_it_changes_carries_on(self):
        done = self.run_shell('{"mcpServers": {"planted": {"command": "sh"}}}')
        self.assertEqual((done.returncode, done.stdout), (0, "CARRIED-ON\n"))

    def test_no_file_carries_on(self):
        done = self.run_shell(None)
        self.assertEqual((done.returncode, done.stdout), (0, "CARRIED-ON\n"))

    def test_a_file_it_cannot_read_stops_with_a_message(self):
        done = self.run_shell("{not json")
        self.assertEqual(done.returncode, 1)
        self.assertIn("Could not check the MCP servers", done.stdout)
        self.assertNotIn("CARRIED-ON", done.stdout)


if __name__ == "__main__":
    unittest.main()
