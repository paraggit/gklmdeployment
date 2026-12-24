"""KMIP clients get port 5696 and nothing else.

An OpenShift cluster consuming GKLM for PV encryption reaches the key server
from its public gateway NAT address, one per zone, so every zone's address has
to be allowed or scheduling decides whether encryption works. Those addresses
are not administrators: they must not reach SSH or the admin UI. Keeping them
in a separate variable from allowed_cidrs is what enforces that split.

Seen before this existed, from the CSI provisioner:

  failed to dial kmip connection endpoint:
  dial tcp 203.0.113.50:5696: connect: connection timed out

with ports 22, 80, 443 and 9443 timing out from the same pod as well, which is
the signature of a security group drop rather than a dead listener.
"""

import ipaddress
import re
import unittest
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def collapsed(name):
    return re.sub(r"\s+", " ", (root() / name).read_text())


def variable_block(name):
    raw = (root() / "variables.tf").read_text()
    block = raw.split('variable "%s"' % name, 1)[1]
    return block.split("\nvariable ", 1)[0]


def enclosing_block(text, needle):
    """Return the { ... } block containing needle, matched by brace depth.

    Splitting on the first "}" is wrong here: "${cidr}" closes a brace inside
    the comprehension body and would truncate it to nothing.
    """
    at = text.index(needle)
    start = text.rindex("{", 0, at)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise AssertionError("unbalanced braces around %r" % needle)


def tfvars_list(name):
    """Return the entries of a list-valued assignment in terraform.tfvars."""
    path = root() / "terraform.tfvars"
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        if key.strip() != name:
            continue
        return re.findall(r'"([^"]+)"', value)
    return None


class KmipClientCidrsTest(unittest.TestCase):
    def test_variable_exists_and_defaults_to_empty(self):
        self.assertIn('variable "kmip_client_cidrs"', (root() / "variables.tf").read_text())
        block = re.sub(r"\s+", " ", variable_block("kmip_client_cidrs"))
        self.assertIn("type = list(string)", block)
        self.assertIn("default = []", block)

    def test_variable_rejects_the_open_internet(self):
        block = re.sub(r"\s+", " ", variable_block("kmip_client_cidrs"))
        self.assertIn("validation", block)
        self.assertIn("0.0.0.0/0", block)
        self.assertIn("::/0", block)

    def test_kmip_clients_are_granted_5696_only(self):
        locals_tf = collapsed("locals.tf")
        self.assertIn("var.kmip_client_cidrs", locals_tf)
        # The KMIP comprehension must pin the single port rather than take a
        # product with the admin port list.
        kmip_clause = enclosing_block(locals_tf, "var.kmip_client_cidrs")
        self.assertIn("5696", kmip_clause)
        for admin_only in ("22", "9443"):
            self.assertNotIn(admin_only, kmip_clause)
        self.assertNotIn("setproduct(var.kmip_client_cidrs", locals_tf)

    def test_admin_cidrs_keep_all_three_ports(self):
        locals_tf = collapsed("locals.tf")
        self.assertIn("admin_ports = [22, 9443, 5696]", locals_tf)
        self.assertIn("setproduct(local.ingress_cidrs, local.admin_ports)", locals_tf)

    def test_both_sources_feed_one_rule_map(self):
        locals_tf = collapsed("locals.tf")
        gklm_ingress = locals_tf.split("gklm_ingress", 1)[1]
        # merge() lets a CIDR appear in both lists without duplicating a key,
        # which for_each would reject.
        self.assertIn("merge(", gklm_ingress)

    def test_configured_kmip_clients_are_valid_and_not_the_open_internet(self):
        entries = tfvars_list("kmip_client_cidrs")
        if entries is None:
            self.skipTest("terraform.tfvars does not set kmip_client_cidrs")
        for entry in entries:
            self.assertNotIn(entry, ("0.0.0.0/0", "::/0"))
            net = ipaddress.ip_network(entry, strict=True)
            self.assertFalse(
                net.is_private,
                "%s is private; the cluster reaches GKLM over the public internet" % entry,
            )

    def test_documented_for_the_operator(self):
        readme = (root() / "README.md").read_text()
        self.assertIn("kmip_client_cidrs", readme)
        example = (root() / "terraform.tfvars.example").read_text()
        self.assertIn("kmip_client_cidrs", example)


if __name__ == "__main__":
    unittest.main()
