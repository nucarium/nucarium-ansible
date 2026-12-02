"""The downloads the box and the container environments' base image share
are pinned to the same releases and checksums in both places, and every
version roles/pins/defaults/main.yml asks for has one.

The box's pins are in the roles' vars and defaults; the base image's are in
its Containerfile, which builds without the roles.
"""

import os
import re
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


def load(path):
    with open(os.path.join(ROOT, path)) as f:
        return yaml.safe_load(f)


def containerfile_step(marker):
    """The RUN step of the base image's Containerfile that mentions marker."""
    with open(os.path.join(ROOT, "roles", "env_runtime", "files", "base", "Containerfile")) as f:
        text = f.read()
    # Each RUN instruction, with its continuation lines.
    steps = re.findall(r"^RUN (?:.*\\\n)*.*$", text, re.M)
    steps = [step for step in steps if marker in step]
    if len(steps) != 1:
        raise AssertionError("%d steps of the Containerfile mention %s" % (len(steps), marker))
    return steps[0]


def case_sums(step):
    """The SHA-256 each case of a step's case statement pins, by its pattern."""
    return dict(re.findall(r"^\s+([A-Za-z0-9._-]+)\) sum=([0-9a-f]{64}) ;;", step, re.M))


class Pins(unittest.TestCase):
    def setUp(self):
        self.settings = load("roles/pins/defaults/main.yml")

    def test_go(self):
        box = load("roles/toolchain/defaults/main.yml")["toolchain_go_sha256"]
        image = case_sums(containerfile_step("GO_VERSION"))
        self.assertEqual(image, {"%s-%s" % (version, arch): sha
                                 for version, archs in box.items() for arch, sha in archs.items()})
        self.assertEqual(set(box[self.settings["go_version"]]), {"amd64", "arm64"})

    def test_chrome_for_testing(self):
        box = load("roles/cloud_parity/defaults/main.yml")["cloud_parity_chrome_sha256"]
        image = case_sums(containerfile_step("CHROME_FOR_TESTING_VERSION"))
        self.assertEqual(image, {"%s-%s" % (version, platform): sha
                                 for version, platforms in box.items() for platform, sha in platforms.items()})
        self.assertEqual(set(box[self.settings["chrome_for_testing_version"]]), {"linux64", "linux-arm64"})

    def test_node(self):
        box = load("roles/cloud_parity/vars/main.yml")["cloud_parity_node_releases"]
        step = containerfile_step("cloud_parity_node_releases")
        image = {pattern: (release, sha) for pattern, release, sha in re.findall(
            r"^\s+([0-9]+-[a-z0-9]+)\) release=([0-9.]+) sum=([0-9a-f]{64}) ;;", step, re.M)}
        self.assertEqual(image, {"%s-%s" % (major, arch): (pin["version"], sha)
                                 for major, pin in box.items() for arch, sha in pin["sha256"].items()})
        for major in (str(self.settings["node_version"]), "22"):
            self.assertEqual(set(box[major]["sha256"]), {"x64", "arm64"}, major)
            self.assertTrue(box[major]["version"].startswith(major + "."), major)

    def test_gradle(self):
        box = load("roles/cloud_parity/defaults/main.yml")["cloud_parity_gradle_sha256"]
        image = case_sums(containerfile_step("GRADLE_VERSION"))
        self.assertEqual(image, box)
        self.assertIn(self.settings["gradle_version"], box)

    def test_nvm(self):
        step = containerfile_step("NVM_VERSION")
        commits = dict(re.findall(r"^\s+([0-9.]+)\) commit=([0-9a-f]{40}) ;;", step, re.M))
        self.assertIn(self.settings["nvm_version"], commits)
        self.assertIn('rev-parse HEAD)" = "$commit"', step)

    def test_python_tools(self):
        box = load("roles/cloud_parity/vars/main.yml")["cloud_parity_pipx_tools"]
        step = containerfile_step("pipx install")
        image = dict(re.findall(r"\b([a-z][a-z0-9_-]*)==([0-9][^\s;]*)", step))
        self.assertEqual(image, {name: str(version) for name, version in box.items()})

    def test_yq(self):
        pins = load("roles/cloud_parity/vars/main.yml")
        step = containerfile_step("mikefarah/yq")
        self.assertEqual(case_sums(step), pins["cloud_parity_yq_sha256"])
        self.assertIn("/releases/download/v%s/" % pins["cloud_parity_yq_version"], step)

    def test_rustup(self):
        pins = load("roles/cloud_parity/vars/main.yml")
        step = containerfile_step("rustup-init")
        self.assertEqual(case_sums(step), pins["cloud_parity_rustup_sha256"])
        self.assertIn("/rustup/archive/%s/" % pins["cloud_parity_rustup_version"], step)

    def test_github_cli_key(self):
        pinned = load("roles/toolchain/vars/main.yml")["toolchain_github_cli_key_fingerprints"]
        step = containerfile_step("githubcli-archive-keyring.gpg")
        self.assertIn("|".join(pinned) + ")", step)

    def test_collections(self):
        for collection in load("requirements.yml")["collections"]:
            self.assertRegex(str(collection.get("version", "")), r"^[0-9]+\.[0-9]+\.[0-9]+$", collection["name"])


if __name__ == "__main__":
    unittest.main()
