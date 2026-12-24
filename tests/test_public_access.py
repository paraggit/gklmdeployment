"""Opening GKLM to the internet must be deliberate and explicit.

The operator asked for access that does not depend on their local address,
because an ISP reassigned it three times in two days and each change locked
the UI and SSH out until someone could run terraform.

That is granted through its own variable rather than by allowing 0.0.0.0/0
into allowed_cidrs. allowed_cidrs keeps rejecting the open internet, so a
stray entry there still fails the plan; exposing a key server stays a separate,
named decision that is visible in a diff.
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


class PublicAccessTest(unittest.TestCase):
    def test_variable_exists_and_is_closed_by_default(self):
        self.assertIn('variable "public_ports"', (root() / "variables.tf").read_text())
        block = re.sub(r"\s+", " ", variable_block("public_ports"))
        self.assertIn("type = list(number)", block)
        # Closed unless asked for: a fresh copy of this stack is not public.
        self.assertIn("default = []", block)

    def test_only_the_three_served_ports_may_be_opened(self):
        block = re.sub(r"\s+", " ", variable_block("public_ports"))
        self.assertIn("validation", block)
        for port in ("22", "9443", "5696"):
            self.assertIn(port, block)

    def test_public_rules_are_built_from_the_variable(self):
        locals_tf = collapsed("locals.tf")
        self.assertIn("var.public_ports", locals_tf)
        self.assertIn('"0.0.0.0/0"', locals_tf)

    def test_allowed_cidrs_still_rejects_the_open_internet(self):
        # The accidental path stays shut even though the deliberate one is open.
        block = re.sub(r"\s+", " ", variable_block("allowed_cidrs"))
        self.assertIn("0.0.0.0/0", block)
        self.assertIn("::/0", block)
        self.assertIn("!contains", block)

    def test_precondition_allows_a_public_only_group(self):
        raw = "\n".join(p.read_text() for p in sorted(root().glob("*.tf")))
        sg = raw.split('resource "ibm_is_security_group" "gklm"', 1)[1].split("\nresource ", 1)[0]
        sg = re.sub(r"\s+", " ", sg)
        # Still refuses a group nobody can reach...
        self.assertIn("length(local.ingress_cidrs) > 0", sg)
        # ...but public_ports is a valid way to be reachable, so the detected
        # address no longer has to exist.
        self.assertIn("length(var.public_ports) > 0", sg)
        # And 0.0.0.0/0 must never arrive through allowed_cidrs.
        self.assertIn('!contains(local.ingress_cidrs, "0.0.0.0/0")', sg)

    def test_documented(self):
        self.assertIn("public_ports", (root() / "README.md").read_text())
        example = (root() / "terraform.tfvars.example").read_text()
        self.assertIn("public_ports", example)
        # The example must not ship a literal open-internet CIDR to copy.
        self.assertNotIn("0.0.0.0/0", example)


if __name__ == "__main__":
    unittest.main()
