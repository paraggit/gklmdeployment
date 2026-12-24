import re
import unittest
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def raw_tf():
    return "\n".join(p.read_text() for p in sorted(root().glob("*.tf")))


def collapsed_tf():
    return re.sub(r"\s+", " ", raw_tf())


class CosInstallerTest(unittest.TestCase):
    def test_the_installer_bucket_is_referenced_not_managed(self):
        text = collapsed_tf()
        self.assertIn('data "ibm_resource_instance" "cos"', text)
        self.assertIn("var.cos_instance_name", text)
        self.assertIn('data "ibm_cos_bucket" "installers"', text)
        self.assertIn("var.installer_cos_bucket", text)
        # Regional in the same region as the VSI, so the pull stays in-region.
        self.assertIn("region_location", text)

    def test_destroy_can_never_delete_the_bucket_or_the_cos_instance(self):
        # terraform destroy tears the GKLM server down routinely. It must not
        # take several gigabytes of licensed installer with it.
        text = collapsed_tf()
        self.assertNotIn('resource "ibm_resource_instance"', text)
        self.assertNotIn('resource "ibm_cos_bucket"', text)
        self.assertNotIn('resource "ibm_cos_bucket_object"', text)

    def test_installer_variables_exist_with_direct_endpoint_default(self):
        raw = raw_tf()
        for name in ("installer_cos_bucket", "installer_cos_object",
                     "installer_cos_endpoint", "installer_sha256",
                     "cos_instance_name"):
            self.assertIn(f'variable "{name}"', raw)
        ep = raw.split('variable "installer_cos_endpoint"', 1)[1].split("\nvariable ", 1)[0]
        self.assertIn("s3.direct.", ep)

    def test_sha256_is_validated_as_a_hex_digest(self):
        raw = raw_tf()
        block = raw.split('variable "installer_sha256"', 1)[1].split("\nvariable ", 1)[0]
        self.assertIn("64", block)
        self.assertIn("a-f0-9", block.replace("A-F", "a-f").lower())

    def test_the_local_upload_path_is_gone(self):
        text = collapsed_tf()
        self.assertNotIn("var.installer_tar", text)
        self.assertNotIn('variable "installer_tar"', raw_tf())
        install = (root() / "install.tf").read_text()
        # The only file provisioner left may be the small install script; the
        # multi-gigabyte archive must never go over the SSH provisioner again.
        for block in install.split('provisioner "file"')[1:]:
            body = block.split("}", 1)[0]
            self.assertNotIn("tar.gz", body)
            self.assertNotIn("source", body)

    def test_guest_downloads_from_cos_with_resume_and_checksum(self):
        install = (root() / "install.tf").read_text()
        self.assertIn("curl", install)
        self.assertIn("-C -", install)          # resume a broken transfer
        self.assertIn("--retry", install)
        self.assertIn("sha256sum", install)
        self.assertIn("var.installer_sha256", install)
        self.assertIn("var.installer_cos_endpoint", install)

    def test_download_uses_a_short_lived_bearer_token_not_the_api_key(self):
        install = (root() / "install.tf").read_text()
        text = collapsed_tf()
        self.assertIn("Authorization: Bearer", install)
        self.assertIn('data "http" "iam_token"', text)
        # The raw API key must never be handed to the guest.
        self.assertNotIn("var.ibmcloud_api_key", install)

    def test_iam_token_request_posts_to_ibm_iam(self):
        text = collapsed_tf()
        self.assertIn("iam.cloud.ibm.com/identity/token", text)
        self.assertIn('method = "POST"', text)


if __name__ == "__main__":
    unittest.main()
