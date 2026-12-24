import re
import unittest
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def template():
    return (root() / "templates" / "cloud-init.yaml.tftpl").read_text()


class SshKeyInjectionTest(unittest.TestCase):
    def test_compute_passes_the_registered_public_keys_to_cloud_init(self):
        compute = (root() / "compute.tf").read_text()
        collapsed = re.sub(r"\s+", " ", compute)
        self.assertIn("ssh_public_keys", collapsed)
        self.assertIn("data.ibm_is_ssh_key.primary.public_key", collapsed)
        self.assertIn("data.ibm_is_ssh_key.shared.public_key", collapsed)

    def test_cloud_init_writes_the_keys_itself(self):
        # Do not rely solely on the provider's own key injection: write the
        # same registered public keys from user_data as well.
        t = template()
        self.assertIn("ssh_authorized_keys:", t)
        self.assertIn("ssh_public_keys", t)
        self.assertIn("for key in ssh_public_keys", t)

    def test_cloud_init_dumps_key_diagnostics_to_the_serial_console(self):
        t = template()
        self.assertIn("/dev/console", t)
        self.assertIn("cloud-init query v1.public_ssh_keys", t)
        self.assertIn("/root/.ssh", t)
        self.assertIn("sshd -T", t)

    def test_diagnostics_run_before_the_selinux_reboot(self):
        t = template()
        self.assertIn("GKLM DIAG", t)
        self.assertLess(
            t.index("GKLM DIAG"),
            t.index("shutdown -r now"),
            "diagnostics must be flushed to the console before the reboot",
        )

    def test_template_still_carries_no_secrets(self):
        t = template().lower()
        for secret in ("password", "api_key", "private_key", "begin rsa", "begin openssh"):
            self.assertNotIn(secret, t)


if __name__ == "__main__":
    unittest.main()
