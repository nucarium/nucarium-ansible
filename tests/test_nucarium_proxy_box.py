"""nucarium-proxy-box (the env_runtime role's files/proxy-box/), which
rewrites each container environment's box.json when the box's addresses
change between runs of the playbook: what it reads from the box's
interfaces and default routes, that it writes the file as the playbook
does, and only where it differs.

    python3 -m unittest discover -s tests
"""
import importlib.machinery
import importlib.util
import os
import pathlib
import shutil
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent / "roles/env_runtime/files/proxy-box/nucarium-proxy-box"
# What tests/proxy.yml renders from the same addresses, when it has run.
RENDERED = HERE.parent / "out/render-proxy/main.box.json"

loader = importlib.machinery.SourceFileLoader("nucarium_proxy_box", str(SCRIPT))
spec = importlib.util.spec_from_loader(loader.name, loader)
box = importlib.util.module_from_spec(spec)
loader.exec_module(box)

# ip -j address show, and the default routes: a LAN address, the tailnet's
# two, a podman bridge, link-local IPv6, loopback, and the same LAN address
# twice; tests/proxy.yml's stand-in facts, as ip prints them.
LINKS = [
    {"ifname": "lo", "addr_info": [{"family": "inet", "local": "127.0.0.1", "scope": "host"},
                                   {"family": "inet6", "local": "::1", "scope": "host"}]},
    {"ifname": "enp1s0", "addr_info": [{"family": "inet", "local": "192.168.1.20", "scope": "global"},
                                       {"family": "inet6", "local": "fe80::5054:ff:fe12:3456", "scope": "link"}]},
    {"ifname": "tailscale0", "addr_info": [{"family": "inet", "local": "100.101.102.103", "scope": "global"},
                                           {"family": "inet6", "local": "fd7a:115c:a1e0::1234", "scope": "global"}]},
    {"ifname": "podman0", "addr_info": [{"family": "inet", "local": "10.88.0.1", "scope": "global"}]},
    {"ifname": "enp1s0.2", "addr_info": [{"family": "inet", "local": "192.168.1.20", "scope": "global"}]},
    {"ifname": "down0", "addr_info": []},
]
ROUTES = [{"dst": "default", "gateway": "192.168.1.1", "dev": "enp1s0"}, {"dst": "10.88.0.0/16", "dev": "podman0"}]
EXPECTED = ["10.88.0.1", "100.101.102.103", "192.168.1.1", "192.168.1.20", "fd7a:115c:a1e0::1234", "fe80::5054:ff:fe12:3456"]


class Addresses(unittest.TestCase):
    def test_every_address_but_loopback_and_the_gateways(self):
        self.assertEqual(box.addresses(LINKS, ROUTES), EXPECTED)

    def test_an_interface_suffix_is_dropped(self):
        links = [{"addr_info": [{"local": "fe80::1%enp1s0", "scope": "link"}]}]
        routes = [{"dst": "default", "gateway": "fe80::2%enp1s0"}]
        self.assertEqual(box.addresses(links, routes), ["fe80::1", "fe80::2"])

    def test_none_found_is_an_empty_list(self):
        self.assertEqual(box.addresses([], []), [])

    @unittest.skipUnless(RENDERED.exists(), "tests/proxy.yml has not rendered box.json")
    def test_written_as_the_playbook_writes_it(self):
        self.assertEqual(box.text_of(EXPECTED), RENDERED.read_text())


class Writing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        for name in ("main", "docs"):
            (self.root / name).mkdir()
            (self.root / name / "rules.json").write_text("{}")
        (self.root / "main" / "box.json").write_text(box.text_of(["192.168.1.20"]))
        (self.root / "docs" / "box.json").write_text(box.text_of(EXPECTED))
        # A folder with no rules, and a link to a folder with some.
        (self.root / "stray").mkdir()
        elsewhere = pathlib.Path(self.tmp.name + "-elsewhere")
        elsewhere.mkdir()
        self.addCleanup(shutil.rmtree, elsewhere)
        (elsewhere / "rules.json").write_text("{}")
        os.symlink(elsewhere, self.root / "linked")
        self.elsewhere = elsewhere

    def test_writes_only_what_differs(self):
        text = box.text_of(EXPECTED)
        self.assertEqual(box.write_all(self.root, text), ["main"])
        self.assertEqual((self.root / "main" / "box.json").read_text(), text)
        self.assertEqual((self.root / "main" / "box.json").stat().st_mode & 0o777, 0o644)
        self.assertFalse((self.root / "stray" / "box.json").exists())
        self.assertFalse((self.elsewhere / "box.json").exists())
        # Nothing to write the second time.
        self.assertEqual(box.write_all(self.root, text), [])

    def test_writes_a_missing_one(self):
        (self.root / "docs" / "box.json").unlink()
        self.assertEqual(box.write_all(self.root, box.text_of(EXPECTED)), ["docs", "main"])


if __name__ == "__main__":
    unittest.main()
