"""agent-gc and the image of Codex: a release's tag goes once no container
has it mounted, and never before. podman removes an image a running
container has mounted, so the script has to know which those are, and
touches none when it cannot tell.

podman is a stand-in on PATH that answers from a few files and records what
it was told to remove.
"""

import json
import os
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "roles", "day2", "files", "agent-gc")
CODEX = "localhost/nucarium-codex"

# images: "<name:tag> <id>" lines. made: what `container inspect` prints,
# one container's command a line; with no such file it fails.
PODMAN = """#!/bin/sh
state="{state}"
case "$1 $2" in
  "image inspect")
    id=$(awk -v ref="$5" '$1 == ref {{ print $2 }}' "$state/images")
    [ -n "$id" ] || exit 1
    echo "$id"
    ;;
  "image exists") grep -q "^$3 " "$state/images" ;;
  "images --noheading")
    case "$3 $5" in
      "--no-trunc reference="*) awk -v repo="${{5#reference=}}:" 'index($1, repo) == 1 {{ print $1, "sha256:" $2 }}' "$state/images" ;;
    esac
    ;;
  "ps --all") echo c1 ;;
  "container inspect") cat "$state/made" ;;
  "rmi "*) echo "$2" >> "$state/removed" ;;
esac
"""


class AgentGcCodex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = self.tmp.name
        bin_dir = os.path.join(self.state, "bin")
        os.makedirs(bin_dir)
        for name, body in (("podman", PODMAN.format(state=self.state)), ("journalctl", "#!/bin/sh\nexit 0\n")):
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, stat.S_IRWXU)
        self.env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"])
        self.env.pop("DRY_RUN", None)
        # Three releases built on this box; the newest is :current.
        with open(os.path.join(self.state, "images"), "w") as f:
            f.write(f"{CODEX}:1.0.0 aaa\n{CODEX}:1.1.0 bbb\n{CODEX}:1.2.0 ccc\n{CODEX}:current ccc\n")

    def tearDown(self):
        self.tmp.cleanup()

    def containers(self, *tags):
        """One container for each tag, made with that release mounted."""
        with open(os.path.join(self.state, "made"), "w") as f:
            for tag in tags:
                f.write(json.dumps(["podman", "run", f"--mount=type=image,source={CODEX}:{tag},destination=/codex", "image"]) + "\n")

    def run_gc(self, **env):
        done = subprocess.run(["bash", SCRIPT], env=dict(self.env, **env), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        removed = os.path.join(self.state, "removed")
        if not os.path.exists(removed):
            return done.stdout, []
        with open(removed) as f:
            return done.stdout, f.read().split()

    def test_removes_a_release_no_container_has_mounted(self):
        self.containers("1.2.0")
        _, removed = self.run_gc()
        self.assertEqual(sorted(removed), [f"{CODEX}:1.0.0", f"{CODEX}:1.1.0"])

    def test_keeps_an_earlier_release_a_container_still_has_mounted(self):
        self.containers("1.1.0", "1.2.0")
        _, removed = self.run_gc()
        self.assertEqual(removed, [f"{CODEX}:1.0.0"])

    def test_removes_nothing_of_it_when_the_containers_cannot_be_listed(self):
        out, removed = self.run_gc()
        self.assertEqual(removed, [])
        self.assertIn(f"skipped {CODEX}: cannot tell which containers have it mounted", out)

    def test_a_dry_run_removes_nothing(self):
        self.containers("1.2.0")
        out, removed = self.run_gc(DRY_RUN="1")
        self.assertEqual(removed, [])
        self.assertIn(f"image tag no environment uses: {CODEX}:1.0.0", out)

    def test_a_box_without_the_image_is_left_alone(self):
        with open(os.path.join(self.state, "images"), "w") as f:
            f.write("")
        self.containers()
        out, removed = self.run_gc()
        self.assertEqual(removed, [])
        self.assertNotIn(CODEX, out)


if __name__ == "__main__":
    unittest.main()
