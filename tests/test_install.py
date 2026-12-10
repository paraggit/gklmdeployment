import unittest
from pathlib import Path

class InstallTest(unittest.TestCase):
    def test_install_is_local_and_accepts_the_license(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "templates" / "install-gklm.sh.tftpl").read_text()
        install = (root / "install.tf").read_text()
        cloud = (root / "templates" / "cloud-init.yaml.tftpl").read_text()
        self.assertIn("/opt/gklm-install", script)
        self.assertIn("-acceptLicense", script)
        self.assertIn("SKLM_Silent_Linux_Resp.xml", script)
        self.assertIn("silent_install.sh", script)
        self.assertIn("reboot-required", script)
        self.assertIn("install-complete", script)
        self.assertIn("9443", script)
        self.assertNotIn("sklm_admin_password", script)
        self.assertNotIn("db2_admin_password", script)
        self.assertNotIn("ibmcloud_api_key", script)
        for secret in ("password", "api_key"):
            self.assertNotIn(secret, cloud.lower())
        self.assertIn('resource "null_resource" "gklm_install"', install)
        self.assertIn('resource "null_resource" "gklm_install_after_reboot"', install)
        self.assertIn("file(var.ssh_private_key_path)", install)
        self.assertIn('user        = "root"', install)
        self.assertIn("var.installer_tar", install)
        managed = "\n".join(path.read_text() for path in sorted(root.glob("*.tf")))
        for forbidden in (
            'resource "ibm_resource_group"',
            'resource "ibm_cis"',
            'resource "ibm_cis_domain"',
            "odf-qe-vpc",
        ):
            self.assertNotIn(forbidden, managed)
