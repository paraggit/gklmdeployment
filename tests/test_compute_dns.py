import re
import unittest
from pathlib import Path

def collapsed_tf():
    root = Path(__file__).resolve().parents[1]
    parts = [path.read_text() for path in sorted(root.glob("*.tf"))]
    cloud = root / "templates" / "cloud-init.yaml.tftpl"
    if cloud.exists():
        parts.append(cloud.read_text())
    return re.sub(r"\s+", " ", "\n".join(parts))

class ComputeDnsTest(unittest.TestCase):
    def test_fqdn_instance_and_single_record(self):
        text = collapsed_tf()
        for required in (
            'fqdn = "${var.dns_record_name}.${var.dns_zone}"',
            'resource "ibm_is_instance" "gklm"',
            'name = "ocs-qe-gklm"',
            "profile = var.instance_profile",
            "size = 100",
            'name = "ocs-qe-gklm-fip"',
            "name = var.dns_record_name",
            'type = "A"',
            "proxied = false",
            "ttl = 300",
            'value = "https://${local.fqdn}:9443"',
            'value = "${local.fqdn}:5696"',
            "security_groups = [ibm_is_security_group.gklm.id]",
            "primary_ipv4_address",
        ):
            self.assertIn(required, text)
        self.assertEqual(text.count('resource "ibm_is_instance"'), 1)
        self.assertEqual(text.count('resource "ibm_cis_dns_record"'), 1)

    def test_cloud_init_has_no_secrets(self):
        text = (Path(__file__).resolve().parents[1] / "templates" / "cloud-init.yaml.tftpl").read_text()
        for secret in ("password", "api_key", "CHANGE_ME", "sklm_admin", "db2_admin"):
            self.assertNotIn(secret, text.lower())
        for required in ("${fqdn}", "SELINUX=disabled", "umask 022", "libaio", "compat-libstdc++", "bash"):
            self.assertIn(required, text)

    def test_cloud_init_packages_include_rhel9_db2_prereqs(self):
        text = (Path(__file__).resolve().parents[1] / "templates" / "cloud-init.yaml.tftpl").read_text()
        packages = text.split("packages:", 1)[1]
        for name in ("bash", "libaio", "libstdc++", "ksh", "libxcrypt-compat", "binutils"):
            self.assertIn(f"- {name}", packages)
        for excluded in ("gcc", "kernel-devel", "libgomp", "compat-libstdc++-33"):
            self.assertNotIn(excluded, packages)
        self.assertIn("compat-libstdc++-33 || true", text)
        self.assertIn("/etc/profile.d/gklm-umask.sh", text)
