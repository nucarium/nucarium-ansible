"""The system roles' secret handling and boot checks, run on the workstation
through tests/system-tasks.yml with stand-ins for tailscale, pro and mokutil
that record what they were given.

- The Tailscale auth key and the Ubuntu Pro token reach their programs on
  standard input, never in the arguments, which any user on a box can read.
- /etc/restic/env holds each value exactly, and sourcing it runs nothing.
- The TPM role stops unless Secure Boot is on and a boot-menu password is
  given (or the box says it has neither), and takes only PCR lists Clevis
  can.
- It stops when a TPM binding the disk already has no longer unseals, and
  says which slot to unbind.
- Each environment whose agent is Codex gets the hooks file nucleated prints
  for it, and no other environment gets one.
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

# A stand-in that records its arguments and its standard input.
RECORDER = """#!/bin/sh
printf '%s\\n' "$@" > "{log}.argv"
cat > "{log}.stdin"
exit 0
"""


class SystemTasks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "bin")
        os.makedirs(self.bin)

    def tearDown(self):
        self.tmp.cleanup()

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, stat.S_IRWXU)

    def recorder(self, name):
        log = os.path.join(self.tmp.name, name)
        self.stub(name, RECORDER.format(log=log))
        return log

    def play(self, tag, extra):
        extra = dict(extra, stub_bin=self.bin)
        return subprocess.run(
            ["ansible-playbook", "-i", "localhost,", PLAYBOOK, "--tags", tag, "-e", json.dumps(extra)],
            cwd=ROOT, capture_output=True, text=True,
        )

    def read(self, path):
        with open(path) as f:
            return f.read()

    # Tailscale and Ubuntu Pro.

    def test_tailscale_auth_key_is_not_an_argument(self):
        key = "tskey-auth-kTESTKEY-0123456789abcdef"
        log = self.recorder("tailscale")
        run = self.play("tailscale", {"secrets": {"tailscale_auth_key": key}})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        argv = self.read(log + ".argv")
        self.assertNotIn(key, argv)
        self.assertIn("--auth-key=file:/dev/stdin", argv.splitlines())
        self.assertEqual(self.read(log + ".stdin").strip(), key)
        self.assertNotIn(key, run.stdout + run.stderr)

    def test_ubuntu_pro_token_is_not_an_argument(self):
        token = "C1TESTproTOKEN0123456789"
        log = self.recorder("pro")
        run = self.play("pro", {"secrets": {"ubuntu_pro_token": token}})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertNotIn(token, self.read(log + ".argv"))
        self.assertEqual(self.read(log + ".argv").splitlines(), ["attach", "--attach-config", "-"])
        # pro reads the attach config as YAML; JSON is YAML.
        self.assertEqual(json.loads(self.read(log + ".stdin")), {"token": token})
        self.assertNotIn(token, run.stdout + run.stderr)

    # The backup's credentials.

    def test_restic_env_holds_each_value_and_runs_nothing(self):
        marker = os.path.join(self.tmp.name, "ran")
        env_file = os.path.join(self.tmp.name, "restic-env")
        values = {
            "RESTIC_REPOSITORY": "s3:https://s3.example.com/bucket/box one",
            "RESTIC_PASSWORD": "p$(touch %s)`touch %s`\"'\\x $HOME ${PATH} #not a comment" % (marker, marker),
            "AWS_ACCESS_KEY_ID": "AKIAEXAMPLE0123",
            "AWS_SECRET_ACCESS_KEY": "a/b+c=d\\\\e' ;touch %s" % marker,
        }
        run = self.play("restic", {"day2_restic_env_file": env_file, "day2_restic_env": values})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(stat.S_IMODE(os.stat(env_file).st_mode), 0o600)
        script = 'set -a; . "$1"; printf "%s\\0" "$RESTIC_REPOSITORY" "$RESTIC_PASSWORD" "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY"'
        out = subprocess.run(["bash", "-c", script, "bash", env_file], capture_output=True, check=True).stdout
        got = out.decode().split("\0")[:-1]
        self.assertEqual(got, list(values.values()))
        self.assertFalse(os.path.exists(marker), "sourcing the file ran a command")
        for value in values.values():
            self.assertNotIn(value, run.stdout + run.stderr)

    def test_restic_env_refuses_a_nul(self):
        run = self.play("restic", {
            "day2_restic_env_file": os.path.join(self.tmp.name, "restic-env"),
            "day2_restic_env": {"RESTIC_PASSWORD": "a\u0000b"},
        })
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("A backup credential has a NUL character in it.", run.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "restic-env")))

    # What the TPM binding rests on.

    def mokutil(self, state):
        self.stub("mokutil", "#!/bin/sh\necho '%s'\n" % state)

    def tpm(self, **extra):
        return self.play("tpm", extra)

    def test_tpm_goes_on_with_secure_boot_and_a_boot_menu_password(self):
        self.mokutil("SecureBoot enabled")
        run = self.tpm(secrets={"grub_password": "x"})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_tpm_stops_when_secure_boot_is_off(self):
        self.mokutil("SecureBoot disabled")
        run = self.tpm(secrets={"grub_password": "x"})
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("Secure Boot is not on (SecureBoot disabled)", run.stdout)

    def test_tpm_stops_without_secure_boot_support(self):
        self.stub("mokutil", "#!/bin/sh\necho \"This system doesn't support Secure Boot\" >&2\nexit 255\n")
        run = self.tpm(secrets={"grub_password": "x"})
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("Secure Boot is not on", run.stdout)

    def test_tpm_stops_when_shim_does_not_check_signatures(self):
        self.stub("mokutil", "#!/bin/sh\nprintf 'SecureBoot enabled\\nSecureBoot validation is disabled in shim\\n'\n")
        run = self.tpm(secrets={"grub_password": "x"})
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("SecureBoot validation is disabled in shim", run.stdout)
        self.assertIn("mokutil --enable-validation", run.stdout)

    def test_tpm_stops_without_a_boot_menu_password(self):
        self.mokutil("SecureBoot enabled")
        for secrets in ({}, {"grub_password": ""}):
            run = self.tpm(secrets=secrets)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("secret_refs.grub_password is empty", run.stdout)

    def test_tpm_goes_on_without_a_password_when_the_box_has_none(self):
        self.mokutil("SecureBoot enabled")
        run = self.tpm(secrets={}, grub_password_required=False)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_tpm_goes_on_without_secure_boot_when_the_box_has_none(self):
        self.mokutil("SecureBoot disabled")
        run = self.tpm(secrets={"grub_password": "x"}, secure_boot_required=False)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_tpm_takes_only_true_or_false_for_what_it_requires(self):
        self.mokutil("SecureBoot enabled")
        for setting in ("secure_boot_required", "grub_password_required"):
            run = self.tpm(secrets={"grub_password": "x"}, **{setting: "no"})
            self.assertNotEqual(run.returncode, 0, setting)
            self.assertIn("are true or false", run.stdout)

    def test_tpm_takes_only_pcr_lists_clevis_can(self):
        self.mokutil("SecureBoot enabled")
        for pcrs in ("7,11", "0"):
            run = self.tpm(secrets={"grub_password": "x"}, tpm_pcr_ids=pcrs)
            self.assertEqual(run.returncode, 0, pcrs + run.stdout)
        for pcrs in ("", "7 8", "7,", "24", "7;reboot", 7):
            run = self.tpm(secrets={"grub_password": "x"}, tpm_pcr_ids=pcrs)
            self.assertNotEqual(run.returncode, 0, pcrs)
            self.assertIn("must be PCR numbers from 0", run.stdout)


    # The bindings the disk already has. The stand-in clevis unseals every
    # slot but those listed in stale, and prints the key when it does.

    KEY = "disk-key-0123456789"

    def clevis(self, stale=()):
        cases = "".join("  *'-s %s') exit 1 ;;\n" % slot for slot in stale)
        self.stub("clevis", "#!/bin/sh\ncase \"$*\" in\n%s  *) echo %s ;;\nesac\n" % (cases, self.KEY))

    def bindings(self, listing):
        return self.play("tpm_bindings", {"tpm_bindings": {"stdout": listing}})

    TPM7 = "%s: tpm2 '{\"hash\":\"sha256\",\"key\":\"ecc\",\"pcr_bank\":\"sha256\",\"pcr_ids\":\"7\"}'"

    def test_tpm_goes_on_when_each_binding_unseals(self):
        self.clevis()
        for listing in ("", self.TPM7 % 1, self.TPM7 % 1 + "\n" + self.TPM7 % 2):
            run = self.bindings(listing)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertNotIn(self.KEY, run.stdout + run.stderr)

    def test_tpm_stops_when_a_binding_no_longer_unseals(self):
        self.clevis(stale=["2"])
        run = self.bindings(self.TPM7 % 1 + "\n" + self.TPM7 % 2)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("no longer unseals the disk key bound in slot 2,", run.stdout)
        self.assertIn("sudo clevis luks unbind -d /dev/nvme0n1p3 -s 2,", run.stdout)
        self.assertNotIn("-s 1,", run.stdout)
        self.assertNotIn(self.KEY, run.stdout + run.stderr)

    def test_tpm_stops_when_bound_to_other_pcrs(self):
        self.clevis()
        run = self.bindings(self.TPM7.replace('"7"', '"7,8"') % 1)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("bound to the TPM with PCRs 7,8", run.stdout)

    # Codex's hooks.

    # nucleated: `hooks print --env <name>` prints a hooks file that names
    # the environment, and records what it was asked and with which
    # configuration. With a file named fail beside its log, it fails.
    NUCLEATED = """#!/bin/sh
printf '%s\\n' "$*" "$NUCLEATED_CONFIG" >> "{log}"
[ -e "{log}.fail" ] && {{ echo "no environment named $4" >&2; exit 1; }}
program=nucleated
[ -e "{log}.other" ] && program=/opt/other/nucleated
printf '{{"hooks": {{"Stop": [{{"hooks": [{{"type": "command", "command": "%s hook Stop --agent codex --env %s"}}]}}]}}}}' "$program" "$4"
"""

    def codex_hooks(self, *args):
        self.etc = os.path.join(self.tmp.name, "etc")
        self.asked = os.path.join(self.tmp.name, "nucleated")
        self.stub("nucleated", self.NUCLEATED.format(log=self.asked))
        self.forgotten = os.path.join(self.tmp.name, "systemctl")
        self.stub("systemctl", '#!/bin/sh\nprintf \'%s\\n\' "$*" >> "{}"\n'.format(self.forgotten))
        for name in ("work-carol", "quiet-carol"):
            os.makedirs(os.path.join(self.etc, name, "codex"), exist_ok=True)
        extra = {
            "stub_bin": self.bin,
            "codex_etc": self.etc,
            "agent_user": "agent",
            "agent_uid": "1001",
            "day2_nucleated": os.path.join(self.bin, "nucleated"),
            "day2_nucleated_config_file": "/home/agent/.config/nucleated/config.toml",
            "environments": [
                {"name": "work-alice"},
                {"name": "work-carol", "agent": "codex"},
                {"name": "quiet-carol", "agent": "codex"},
            ],
        }
        return subprocess.run(
            ["ansible-playbook", "-i", "localhost,", PLAYBOOK, "--tags", "codex_hooks", "-e", json.dumps(extra), *args],
            cwd=ROOT, capture_output=True, text=True,
        )

    def hooks_file(self, name):
        return os.path.join(self.etc, name, "codex", "hooks.json")

    def test_each_codex_environment_gets_the_hooks_nucleated_prints_for_it(self):
        run = self.codex_hooks()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        # What nucleated printed, with the box's own copy by its full path
        # in place of its name.
        nucleated = os.path.join(self.bin, "nucleated")
        for name in ("work-carol", "quiet-carol"):
            hooks = json.loads(self.read(self.hooks_file(name)))
            self.assertEqual(
                hooks,
                {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": f"{nucleated} hook Stop --agent codex --env {name}"}]}]}},
            )
            # Root's in the container, and read there by any user.
            self.assertEqual(stat.S_IMODE(os.stat(self.hooks_file(name)).st_mode), 0o644)
        # Asked once for each, by name, with the daemon's own configuration,
        # and never for a login of another agent.
        config = "/home/agent/.config/nucleated/config.toml"
        self.assertEqual(
            self.read(self.asked).splitlines(),
            ["hooks print --env work-carol", config, "hooks print --env quiet-carol", config],
        )
        self.assertFalse(os.path.exists(os.path.join(self.etc, "work-alice")))
        # Each unit's failed starts are forgotten once its hooks are there,
        # and not again by a run that changes none.
        forgotten = ["--user reset-failed agent-env-work-carol.service", "--user reset-failed agent-env-quiet-carol.service"]
        self.assertEqual(self.read(self.forgotten).splitlines(), forgotten)
        again = self.codex_hooks()
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(self.read(self.forgotten).splitlines(), forgotten)

    def test_codex_hooks_stop_the_run_when_they_cannot_name_the_boxes_nucleated(self):
        with open(os.path.join(self.tmp.name, "nucleated.other"), "w"):
            pass
        run = self.codex_hooks()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("cannot name the box's own nucleated", " ".join((run.stdout + run.stderr).split()))
        self.assertFalse(os.path.exists(self.hooks_file("work-carol")))

    def test_codex_hooks_stop_the_run_when_nucleated_has_none(self):
        with open(os.path.join(self.tmp.name, "nucleated.fail"), "w"):
            pass
        run = self.codex_hooks()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("no environment named work-carol", run.stdout + run.stderr)
        self.assertFalse(os.path.exists(self.hooks_file("work-carol")))

    def test_a_dry_run_goes_on_without_hooks_for_an_environment_nucleated_does_not_know_yet(self):
        with open(os.path.join(self.tmp.name, "nucleated.fail"), "w"):
            pass
        run = self.codex_hooks("--check")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertFalse(os.path.exists(self.hooks_file("work-carol")))


if __name__ == "__main__":
    unittest.main()
