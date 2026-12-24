import re
import unittest
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def raw_tf():
    return "\n".join(path.read_text() for path in sorted(root().glob("*.tf")))


def collapsed_tf():
    return re.sub(r"\s+", " ", raw_tf())


class IpAutodetectTest(unittest.TestCase):
    def test_http_provider_is_declared(self):
        versions = (root() / "versions.tf").read_text()
        block = versions.split("required_providers", 1)[1]
        self.assertIn("hashicorp/http", block)

    def test_public_ip_is_looked_up_behind_a_toggle(self):
        text = collapsed_tf()
        self.assertIn('data "http" "my_ip"', text)
        self.assertIn("count = var.detect_my_ip ? 1 : 0", text)
        self.assertIn("url = var.ip_lookup_url", text)

    def test_detect_my_ip_defaults_on_and_lookup_url_is_https(self):
        raw = raw_tf()
        toggle = raw.split('variable "detect_my_ip"', 1)[1].split("\nvariable ", 1)[0]
        self.assertIn("type    = bool", toggle)
        self.assertIn("default = true", toggle)
        lookup = raw.split('variable "ip_lookup_url"', 1)[1].split("\nvariable ", 1)[0]
        self.assertRegex(lookup, r'default\s*=\s*"https://')

    def test_detected_address_is_trimmed_validated_and_made_a_host_cidr(self):
        locals_tf = (root() / "locals.tf").read_text()
        self.assertIn("trimspace(", locals_tf)
        # Only a bare IPv4 literal may become a rule, never an error page body.
        self.assertIn("detected_ip", locals_tf)
        self.assertRegex(locals_tf, r"/32")
        self.assertIn("regex", locals_tf)

    def test_ingress_cidrs_merge_detected_ip_with_extra_allowed_cidrs(self):
        locals_tf = re.sub(r"\s+", " ", (root() / "locals.tf").read_text())
        self.assertIn("ingress_cidrs", locals_tf)
        self.assertIn("var.allowed_cidrs", locals_tf)
        self.assertIn("distinct(", locals_tf)
        self.assertIn("setproduct(local.ingress_cidrs", locals_tf)

    def test_security_group_refuses_an_empty_or_open_ingress_list(self):
        raw = raw_tf()
        sg = raw.split('resource "ibm_is_security_group" "gklm"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("precondition", sg)
        self.assertIn("length(local.ingress_cidrs) > 0", sg)
        self.assertIn("0.0.0.0/0", sg)
        self.assertIn("::/0", sg)


if __name__ == "__main__":
    unittest.main()
