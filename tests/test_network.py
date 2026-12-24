import re
import unittest
from pathlib import Path

def collapsed_tf():
    root = Path(__file__).resolve().parents[1]
    text = "\n".join(path.read_text() for path in sorted(root.glob("*.tf")))
    return re.sub(r"\s+", " ", text)

class NetworkTest(unittest.TestCase):
    def test_new_vpc_names_and_ingress_ports(self):
        text = collapsed_tf()
        for required in (
            'resource "ibm_is_vpc" "gklm"',
            'name = "ocs-qe-gklm-vpc"',
            'address_prefix_management = "auto"',
            'name = "ocs-qe-gklm-pgw"',
            'name = "ocs-qe-gklm-subnet"',
            "total_ipv4_address_count = 256",
            'name = "ocs-qe-gklm-sg"',
            "admin_ports = [22, 9443, 5696]",
            "setproduct(local.ingress_cidrs, local.admin_ports)",
        ):
            self.assertIn(required, text)
        for closed in ("1441", "3801", "9080", "50100"):
            self.assertNotIn(closed, text)
        self.assertEqual(text.count('resource "ibm_is_vpc"'), 1)

    def test_ingress_uses_allowed_cidrs_and_egress_is_open(self):
        raw = "\n".join(
            path.read_text()
            for path in sorted(Path(__file__).resolve().parents[1].glob("*.tf"))
        )
        ingress = raw.split('resource "ibm_is_security_group_rule" "ingress"', 1)[1].split("\nresource ", 1)[0]
        egress = raw.split('resource "ibm_is_security_group_rule" "egress"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("each.value.cidr", ingress)
        self.assertNotIn("0.0.0.0/0", ingress)
        self.assertIn('direction = "outbound"', re.sub(r"\s+", " ", egress))
        self.assertIn('remote = "0.0.0.0/0"', re.sub(r"\s+", " ", egress))
