"""The admin REST API has to answer on a port a corporate proxy will tunnel to.

ocs-ci deploys run on Jenkins runners that have no direct egress. Everything
leaves through squid.corp.redhat.com:3128, and that proxy answers CONNECT for
a fixed port list. Probing it from a host that can reach it:

    443    ALLOWED by squid, no listener on GKLM
    6443   ALLOWED by squid, no listener on GKLM
    9443   DENIED by squid (403, port not in CONNECT allowlist)
    5696   DENIED by squid (403, port not in CONNECT allowlist)

So a deploy pointed at 9443 fails before a packet reaches this host:

    urllib3 ProxyError('Unable to connect to proxy',
                       OSError('Tunnel connection failed: 403 Forbidden'))

and taking the proxy out of the path only swaps that for a timeout, because
the runner has no route of its own:

    ConnectTimeoutError('Connection to 203.0.113.50 timed out')

The fix is to republish Liberty's 9443 endpoint on 443, where squid will carry
it. KMIP on 5696 is untouched: that traffic goes from the ODF pods in IBM
Cloud straight to this host and never meets the proxy.
"""

import re
import unittest
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def collapsed(name):
    return re.sub(r"\s+", " ", (root() / name).read_text())


def variable_block(name):
    raw = (root() / "variables.tf").read_text()
    return raw.split('variable "%s"' % name, 1)[1].split("\nvariable ", 1)[0]


class AdminProxyPortTest(unittest.TestCase):
    def test_defaults_to_a_port_the_proxy_allows(self):
        block = re.sub(r"\s+", " ", variable_block("admin_proxy_port"))
        self.assertIn("type = number", block)
        self.assertIn("default = 443", block)

    def test_only_proxy_reachable_ports_or_off(self):
        # 9443 must not be settable here: forwarding it onto itself is a loop,
        # and it is the port that does not work in the first place.
        block = re.sub(r"\s+", " ", variable_block("admin_proxy_port"))
        self.assertIn("contains([0, 443, 6443], var.admin_proxy_port)", block)

    def test_public_ports_accepts_the_forwarder(self):
        # Opening the forwarder is still a named decision in public_ports; the
        # validation just has to stop rejecting it.
        block = re.sub(r"\s+", " ", variable_block("public_ports"))
        for port in ("22", "443", "6443", "9443", "5696"):
            self.assertIn(port, block)


class AdminProxyRulesTest(unittest.TestCase):
    def test_security_group_opens_the_forwarder(self):
        locals_tf = collapsed("locals.tf")
        self.assertIn("proxy_ports", locals_tf)
        self.assertIn("setproduct(local.ingress_cidrs, local.proxy_ports)", locals_tf)

    def test_disabled_port_opens_nothing(self):
        locals_tf = collapsed("locals.tf")
        self.assertIn("var.admin_proxy_port == 0 ? [] :", locals_tf)

    def test_admin_ports_are_left_alone(self):
        # The forwarder is not a port GKLM serves, so it stays out of the list
        # that describes what GKLM serves.
        self.assertIn("admin_ports = [22, 9443, 5696]", collapsed("locals.tf"))


class AdminProxyProvisionTest(unittest.TestCase):
    def test_resource_is_separate_from_the_install(self):
        tf = collapsed("admin-proxy.tf")
        self.assertIn('resource "null_resource" "gklm_admin_proxy"', tf)
        # A password rotation re-runs the installers. It must not re-run this.
        self.assertNotIn("sklm_admin_password", tf)
        self.assertIn("depends_on = [null_resource.gklm_install_after_reboot]", tf)

    def test_resource_disappears_when_switched_off(self):
        self.assertIn("count = var.admin_proxy_port == 0 ? 0 : 1", collapsed("admin-proxy.tf"))

    def test_rerun_when_the_script_changes(self):
        self.assertIn("filesha256", collapsed("admin-proxy.tf"))

    def test_script_adds_no_package_and_terminates_no_tls(self):
        script = (root() / "templates" / "admin-proxy.sh.tftpl").read_text()
        # systemd-socket-proxyd ships with systemd, so nothing is installed,
        # and it forwards bytes: Liberty keeps presenting its own certificate.
        self.assertIn("/usr/lib/systemd/systemd-socket-proxyd", script)
        self.assertNotIn("dnf install", script)
        self.assertNotIn("yum install", script)

    def test_script_leaves_liberty_config_alone(self):
        # Moving httpsPort would take the UI off 9443 too, and the GKLM
        # installer owns server.xml. Comments may discuss it; code may not
        # touch it.
        script = (root() / "templates" / "admin-proxy.sh.tftpl").read_text()
        code = "\n".join(
            line for line in script.splitlines() if not line.lstrip().startswith("#")
        )
        self.assertNotIn("server.xml", code)
        self.assertNotIn("httpsPort", code)

    def test_script_verifies_the_path_before_succeeding(self):
        # A started unit is not a reachable API: the service is socket
        # activated and does not spawn until something connects.
        script = (root() / "templates" / "admin-proxy.sh.tftpl").read_text()
        self.assertIn("/GKLM/rest/v1/ckms/login", script)
        self.assertIn("exit 1", script)


class AdminProxyDocumentedTest(unittest.TestCase):
    def test_output_points_callers_at_the_right_port(self):
        self.assertIn("admin_api_endpoint", collapsed("outputs.tf"))

    def test_documented(self):
        self.assertIn("admin_proxy_port", (root() / "README.md").read_text())
        self.assertIn("admin_proxy_port", (root() / "terraform.tfvars.example").read_text())


if __name__ == "__main__":
    unittest.main()
