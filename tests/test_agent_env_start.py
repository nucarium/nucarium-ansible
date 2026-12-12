"""agent-env-start, run as a container environment's unit runs it before the
container starts: it refuses to start when one of the nucleus's files, or of
its login's, that the container gets read-only is missing, a link or the
wrong kind, and otherwise lists each bare repository's hooks folder to mount
read-only.

For an environment whose agent is Codex it wants, in place of the login's
Claude Code files, the nucleus's .codex, the three files the container has
as /etc/codex, and the box's image of Codex.

podman is a stand-in on PATH that says every image exists, or every one but
those a test names.
"""

import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "agent_servers", "files", "agent-env-start")


LOGIN_FOLDERS = (
    "skills", "rules", "agents", "commands", "output-styles", "plugins",
    "hooks", "workflows", "routines", "dev-mods",
)


class AgentEnvStart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.nucleus = os.path.join(root, "workspace")
        os.makedirs(os.path.join(self.nucleus, ".claude"))
        os.makedirs(os.path.join(self.nucleus, ".seeds"))
        os.makedirs(os.path.join(self.nucleus, ".repos", "web.git", "hooks"))
        os.makedirs(os.path.join(self.nucleus, ".worktrees"))
        for name in (".claude/settings.json", ".mcp.json", "AGENTS.md", "CLAUDE.md"):
            with open(os.path.join(self.nucleus, name), "w") as f:
                f.write("{}\n")
        bin_dir = os.path.join(root, "bin")
        os.makedirs(bin_dir)
        podman = os.path.join(bin_dir, "podman")
        with open(podman, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(podman, stat.S_IRWXU)
        self.env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
        self.out = os.path.join(root, "volumes")
        self.login = os.path.join(root, ".claude-main")
        for name in LOGIN_FOLDERS:
            os.makedirs(os.path.join(self.login, name))
        for name in ("settings.json", "CLAUDE.md", "loop.md", ".claude.json"):
            with open(os.path.join(self.login, name), "w") as f:
                f.write("{}\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_start(self):
        return subprocess.run(
            ["bash", SCRIPT, "main", self.nucleus, self.out, self.login],
            env=self.env, capture_output=True, text=True,
        )

    def path(self, name):
        return os.path.join(self.nucleus, name)

    def assert_refused(self, name, why):
        done = self.run_start()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(f"{name} in the nucleus is {why}", done.stdout)
        self.assertFalse(os.path.exists(self.out))

    def test_lists_the_hooks_of_each_repository(self):
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        hooks = self.path(".repos/web.git/hooks")
        with open(self.out) as f:
            self.assertEqual(f.read(), f"NUCARIUM_HOOK_VOLUMES=--volume={hooks}:{hooks}:ro\n")

    def test_lists_the_hooks_of_a_repository_in_an_owner_folder(self):
        os.makedirs(self.path(".repos/octo/api.git/hooks"))
        os.makedirs(self.path(".repos/octo/cli.git/hooks"))
        os.makedirs(self.path(".repos/_/tool.git/hooks"))
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(self.out) as f:
            listed = f.read().removeprefix("NUCARIUM_HOOK_VOLUMES=").split()
        for name in (".repos/web.git", ".repos/octo/api.git", ".repos/octo/cli.git", ".repos/_/tool.git"):
            hooks = self.path(name + "/hooks")
            self.assertIn(f"--volume={hooks}:{hooks}:ro", listed)

    def test_mounts_each_repository_and_owner_folder_on_its_own(self):
        # A folder that holds a mount can be renamed, and the mount goes
        # with it; a mount itself cannot. So the folders above each
        # read-only hooks folder, up to .repos (a mount of the unit's
        # own), are mounts too.
        os.makedirs(self.path(".repos/octo/api.git/hooks"))
        os.makedirs(self.path(".repos/octo/cli.git/hooks"))
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(self.out) as f:
            listed = f.read().removeprefix("NUCARIUM_HOOK_VOLUMES=").split()
        for name in (".repos/octo/api.git", ".repos/octo/cli.git"):
            repo = self.path(name)
            self.assertIn(f"--volume={repo}:{repo}", listed)
        owner = self.path(".repos/octo")
        self.assertEqual(listed.count(f"--volume={owner}:{owner}"), 1)
        repos = self.path(".repos")
        self.assertNotIn(f"--volume={repos}:{repos}", listed)

    def test_leaves_a_repository_outside_an_owner_folder_movable(self):
        # nucleated moves a repository at .repos/<name>.git (made before
        # nucleate 0.12.0) into its owner's folder, inside the container,
        # by renaming it, which a mount of its own would refuse.
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(self.out) as f:
            listed = f.read().removeprefix("NUCARIUM_HOOK_VOLUMES=").split()
        repo = self.path(".repos/web.git")
        hooks = self.path(".repos/web.git/hooks")
        self.assertNotIn(f"--volume={repo}:{repo}", listed)
        self.assertIn(f"--volume={hooks}:{hooks}:ro", listed)

    def test_skips_an_owner_folder_that_is_a_link(self):
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "x.git", "hooks"))
        os.symlink(elsewhere, self.path(".repos/octo"))
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(self.out) as f:
            self.assertNotIn("x.git", f.read())

    def test_skips_a_repository_whose_hooks_are_a_link(self):
        os.makedirs(self.path(".repos/odd.git"))
        os.symlink(self.path(".seeds"), self.path(".repos/odd.git/hooks"))
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(self.out) as f:
            self.assertNotIn("odd.git", f.read())

    def test_refuses_repos_as_a_link(self):
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "x.git", "hooks"))
        os.rename(self.path(".repos"), os.path.join(self.tmp.name, "repos-moved"))
        os.symlink(elsewhere, self.path(".repos"))
        done = self.run_start()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(".repos in the nucleus is a link", done.stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_refuses_worktrees_as_a_link(self):
        os.rmdir(self.path(".worktrees"))
        os.symlink(os.path.join(self.tmp.name), self.path(".worktrees"))
        done = self.run_start()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(".worktrees in the nucleus is a link", done.stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_refuses_a_missing_claude_md(self):
        os.remove(self.path("CLAUDE.md"))
        self.assert_refused("CLAUDE.md", "missing")

    def test_refuses_mcp_json_as_a_link(self):
        os.remove(self.path(".mcp.json"))
        os.symlink(self.path("AGENTS.md"), self.path(".mcp.json"))
        self.assert_refused(".mcp.json", "a link")

    def test_refuses_a_missing_agents_md(self):
        os.remove(self.path("AGENTS.md"))
        self.assert_refused("AGENTS.md", "missing")

    def test_refuses_agents_md_as_a_link(self):
        os.remove(self.path("AGENTS.md"))
        os.symlink(self.path(".seeds"), self.path("AGENTS.md"))
        self.assert_refused("AGENTS.md", "a link")

    def test_refuses_a_link_to_a_file_where_settings_belong(self):
        os.remove(self.path(".claude/settings.json"))
        os.symlink(self.path("AGENTS.md"), self.path(".claude/settings.json"))
        self.assert_refused(".claude/settings.json", "a link")

    def test_refuses_a_missing_claude_folder(self):
        os.remove(self.path(".claude/settings.json"))
        os.rmdir(self.path(".claude"))
        self.assert_refused(".claude", "missing")

    def test_refuses_a_file_where_seeds_belong(self):
        os.rmdir(self.path(".seeds"))
        with open(self.path(".seeds"), "w") as f:
            f.write("")
        self.assert_refused(".seeds", "not a folder")

    def test_refuses_a_folder_where_agents_md_belongs(self):
        os.remove(self.path("AGENTS.md"))
        os.makedirs(self.path("AGENTS.md"))
        self.assert_refused("AGENTS.md", "not a file")

    def assert_login_refused(self, name, why):
        done = self.run_start()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(f"{name} in its login's folder is {why}", done.stdout)
        self.assertFalse(os.path.exists(self.out))

    def test_refuses_login_settings_as_a_link(self):
        os.remove(os.path.join(self.login, "settings.json"))
        os.symlink(self.path("AGENTS.md"), os.path.join(self.login, "settings.json"))
        self.assert_login_refused("settings.json", "a link")

    def test_refuses_a_missing_login_claude_md(self):
        os.remove(os.path.join(self.login, "CLAUDE.md"))
        self.assert_login_refused("CLAUDE.md", "missing")

    def test_refuses_login_skills_as_a_file(self):
        os.rmdir(os.path.join(self.login, "skills"))
        with open(os.path.join(self.login, "skills"), "w") as f:
            f.write("")
        self.assert_login_refused("skills", "not a folder")

    def test_refuses_each_missing_login_folder(self):
        for name in LOGIN_FOLDERS:
            with self.subTest(name=name):
                os.rmdir(os.path.join(self.login, name))
                self.assert_login_refused(name, "missing")
                os.makedirs(os.path.join(self.login, name))

    def test_refuses_a_missing_login_loop_md(self):
        os.remove(os.path.join(self.login, "loop.md"))
        self.assert_login_refused("loop.md", "missing")

    def test_refuses_login_loop_md_as_a_folder(self):
        os.remove(os.path.join(self.login, "loop.md"))
        os.makedirs(os.path.join(self.login, "loop.md"))
        self.assert_login_refused("loop.md", "not a file")

    def test_refuses_login_rules_as_a_link(self):
        os.rmdir(os.path.join(self.login, "rules"))
        os.symlink(self.nucleus, os.path.join(self.login, "rules"))
        self.assert_login_refused("rules", "a link")

    def test_refuses_a_login_folder_that_is_a_link(self):
        moved = self.login + "-moved"
        os.rename(self.login, moved)
        os.symlink(moved, self.login)
        done = self.run_start()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("missing or not a folder", done.stdout)


CODEX_IMAGE = "localhost/nucarium-codex:1.2.3"


class AgentEnvStartCodex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.nucleus = os.path.join(root, "workspace")
        for name in (".claude", ".seeds", ".codex", ".agents", ".repos/web.git/hooks", ".worktrees"):
            os.makedirs(os.path.join(self.nucleus, name))
        for name in (".claude/settings.json", ".mcp.json", "AGENTS.md", "CLAUDE.md"):
            with open(os.path.join(self.nucleus, name), "w") as f:
                f.write("{}\n")
        # Empty: the container has AGENTS.md mounted on it.
        with open(os.path.join(self.nucleus, "AGENTS.override.md"), "w"):
            pass
        # The login's folder, with nothing of Claude Code's in it.
        self.login = os.path.join(root, ".codex-main")
        os.makedirs(self.login)
        self.settings = os.path.join(root, "etc-codex")
        os.makedirs(self.settings)
        for name in ("config.toml", "requirements.toml", "hooks.json"):
            with open(os.path.join(self.settings, name), "w") as f:
                f.write("\n")
        self.bin = os.path.join(root, "bin")
        os.makedirs(self.bin)
        self.podman()
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"])
        self.out = os.path.join(root, "volumes")

    def tearDown(self):
        self.tmp.cleanup()

    def podman(self, missing=""):
        """A podman that has every image but the one named."""
        path = os.path.join(self.bin, "podman")
        with open(path, "w") as f:
            f.write('#!/bin/sh\n[ "$1 $2" = "image exists" ] && [ "$3" = "%s" ] && exit 1\nexit 0\n' % missing)
        os.chmod(path, stat.S_IRWXU)

    def run_start(self):
        return subprocess.run(
            ["bash", SCRIPT, "main", self.nucleus, self.out, self.login, "codex", self.settings, CODEX_IMAGE],
            env=self.env, capture_output=True, text=True,
        )

    def assert_refused(self, said):
        done = self.run_start()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(said, done.stdout)
        self.assertFalse(os.path.exists(self.out))

    def test_starts_with_a_login_folder_that_holds_nothing_of_claude_codes(self):
        done = self.run_start()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        hooks = os.path.join(self.nucleus, ".repos/web.git/hooks")
        with open(self.out) as f:
            self.assertEqual(f.read(), f"NUCARIUM_HOOK_VOLUMES=--volume={hooks}:{hooks}:ro\n")

    def test_refuses_a_missing_codex_folder_in_the_nucleus(self):
        os.rmdir(os.path.join(self.nucleus, ".codex"))
        self.assert_refused(".codex in the nucleus is missing")

    def test_refuses_the_nucleus_codex_folder_as_a_link(self):
        os.rmdir(os.path.join(self.nucleus, ".codex"))
        os.symlink(self.login, os.path.join(self.nucleus, ".codex"))
        self.assert_refused(".codex in the nucleus is a link")

    def test_refuses_a_missing_skills_folder_in_the_nucleus(self):
        os.rmdir(os.path.join(self.nucleus, ".agents"))
        self.assert_refused(".agents in the nucleus is missing")

    def test_refuses_a_missing_or_linked_file_for_the_instructions_to_be_mounted_on(self):
        override = os.path.join(self.nucleus, "AGENTS.override.md")
        os.remove(override)
        self.assert_refused("AGENTS.override.md in the nucleus is missing")
        os.symlink(os.path.join(self.login, "AGENTS.md"), override)
        self.assert_refused("AGENTS.override.md in the nucleus is a link")

    def test_refuses_each_missing_file_of_codex_settings(self):
        for name in ("config.toml", "requirements.toml", "hooks.json"):
            with self.subTest(name=name):
                path = os.path.join(self.settings, name)
                os.remove(path)
                self.assert_refused(f"{name} in Codex's settings ({self.settings}) is missing")
                with open(path, "w") as f:
                    f.write("\n")

    def test_refuses_hooks_as_a_link(self):
        path = os.path.join(self.settings, "hooks.json")
        os.remove(path)
        os.symlink(os.path.join(self.settings, "config.toml"), path)
        self.assert_refused(f"hooks.json in Codex's settings ({self.settings}) is a link")

    def test_refuses_a_missing_settings_folder(self):
        for name in ("config.toml", "requirements.toml", "hooks.json"):
            os.remove(os.path.join(self.settings, name))
        os.rmdir(self.settings)
        self.assert_refused(f"Codex's settings folder {self.settings} is missing or not a folder")

    def test_refuses_without_the_image_of_codex(self):
        self.podman(missing=CODEX_IMAGE)
        self.assert_refused(f"the box has no image of Codex at this release ({CODEX_IMAGE})")

    def test_refuses_without_the_environments_image(self):
        self.podman(missing="localhost/nucarium-env-main:current")
        self.assert_refused("Environment main has no image yet")

    def test_refuses_a_login_folder_that_is_a_link(self):
        moved = self.login + "-moved"
        os.rename(self.login, moved)
        os.symlink(moved, self.login)
        self.assert_refused("missing or not a folder")


if __name__ == "__main__":
    unittest.main()
