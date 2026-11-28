"""session-env.sh, run as a session's SessionStart hook runs it: the lines it
appends to CLAUDE_ENV_FILE, sourced by bash as the session sources them,
give the session a GitHub token in GH_TOKEN and GITHUB_TOKEN.

Where the GitHub App's token cannot be read (here, and in a container
environment with a GitHub identity of its own), a GITHUB_TOKEN the session
already has is kept, and GH_TOKEN is the same. With none, both are empty.

The packages token in ~/.npmrc is NODE_AUTH_TOKEN only when the hook is
told --npm-token; with --sandbox the caches and homes of the session's
package and build tools are in folders of their own.
"""

import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get("SESSION_ENV_SCRIPT", os.path.join(HERE, "..", "roles", "claude", "files", "session-env.sh"))
NAMES = ["GH_TOKEN", "GITHUB_TOKEN", "NODE_AUTH_TOKEN", "XDG_CACHE_HOME", "npm_config_cache", "COREPACK_HOME",
         "GRADLE_USER_HOME", "GOPATH", "GOCACHE", "CARGO_HOME", "MAVEN_OPTS", "MAVEN_USER_HOME", "PIP_CACHE_DIR",
         "UV_CACHE_DIR", "POETRY_CACHE_DIR", "WRANGLER_LOG_PATH"]
APP_TOKEN = "/run/agent-tokens/github"


@unittest.skipIf(os.access(APP_TOKEN, os.R_OK), "the GitHub App's token is readable here")
class SessionEnv(unittest.TestCase):
    def session(self, *options, npmrc=None, **given):
        """The variables a session of environment main has, as the home
        folder they name them in (HOME) and the variables themselves."""
        with tempfile.TemporaryDirectory() as tmp:
            if npmrc is not None:
                with open(os.path.join(tmp, ".npmrc"), "w") as f:
                    f.write(npmrc)
            env_file = os.path.join(tmp, "env")
            env = {"PATH": os.environ["PATH"], "HOME": tmp, "CLAUDE_ENV_FILE": env_file}
            env.update(given)
            hook = subprocess.run(["bash", SCRIPT, "main", *options], env=env, capture_output=True, text=True)
            self.assertEqual(hook.returncode, 0, hook.stderr)
            env.pop("CLAUDE_ENV_FILE")
            shown = subprocess.run(
                ["bash", "-c", '. "$1"; shift; exec python3 -c "import json, os, sys; print(json.dumps({n: os.environ.get(n) for n in sys.argv[1:]}))" "$@"',
                 "bash", env_file, *NAMES],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(shown.returncode, 0, shown.stderr)
            return tmp, json.loads(shown.stdout)

    def tokens(self, **given):
        _, found = self.session(**given)
        return {"GH_TOKEN": found["GH_TOKEN"], "GITHUB_TOKEN": found["GITHUB_TOKEN"]}

    def test_keeps_an_own_github_token(self):
        self.assertEqual(self.tokens(GITHUB_TOKEN="own-token"),
                         {"GH_TOKEN": "own-token", "GITHUB_TOKEN": "own-token"})

    def test_both_empty_with_no_token(self):
        self.assertEqual(self.tokens(), {"GH_TOKEN": "", "GITHUB_TOKEN": ""})

    def test_an_empty_github_token_is_no_token(self):
        self.assertEqual(self.tokens(GITHUB_TOKEN="", GH_TOKEN="stale"),
                         {"GH_TOKEN": "", "GITHUB_TOKEN": ""})

    NPMRC = "//npm.pkg.github.com/:_authToken=packages-token\n"

    def test_the_packages_token_is_no_variable_unless_asked_for(self):
        for options in ([], ["--sandbox"]):
            with self.subTest(options=options):
                _, found = self.session(*options, npmrc=self.NPMRC)
                self.assertIsNone(found["NODE_AUTH_TOKEN"])

    def test_the_packages_token_as_a_variable_when_asked_for(self):
        _, found = self.session("--sandbox", "--npm-token", npmrc=self.NPMRC)
        self.assertEqual(found["NODE_AUTH_TOKEN"], "packages-token")

    def test_sandboxed_tools_keep_their_caches_in_their_own_folders(self):
        home, found = self.session("--sandbox")
        self.assertEqual({n: found[n] for n in NAMES[3:]}, {
            "XDG_CACHE_HOME": home + "/.cache/sandbox",
            "npm_config_cache": home + "/.cache/sandbox/npm",
            "COREPACK_HOME": home + "/.cache/sandbox/corepack",
            "GRADLE_USER_HOME": home + "/.cache/sandbox/gradle",
            "GOPATH": home + "/.cache/sandbox/go",
            "GOCACHE": home + "/.cache/sandbox/go-build",
            "CARGO_HOME": home + "/.cache/sandbox/cargo",
            "MAVEN_OPTS": "-Dmaven.repo.local=" + home + "/.cache/sandbox/m2/repository",
            "MAVEN_USER_HOME": home + "/.cache/sandbox/m2",
            "PIP_CACHE_DIR": home + "/.cache/sandbox/pip",
            "UV_CACHE_DIR": home + "/.cache/sandbox/uv",
            "POETRY_CACHE_DIR": home + "/.cache/sandbox/pypoetry",
            "WRANGLER_LOG_PATH": home + "/.cache/sandbox/wrangler/logs",
        })

    def test_maven_options_already_set_are_kept(self):
        home, found = self.session("--sandbox", MAVEN_OPTS="-Xmx2g")
        self.assertEqual(found["MAVEN_OPTS"], "-Dmaven.repo.local=" + home + "/.cache/sandbox/m2/repository -Xmx2g")

    def test_outside_a_sandbox_the_tools_keep_their_own_folders(self):
        _, found = self.session()
        self.assertEqual({n: found[n] for n in NAMES[3:]}, dict.fromkeys(NAMES[3:]))


if __name__ == "__main__":
    unittest.main()
