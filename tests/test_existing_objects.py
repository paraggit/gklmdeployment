import re
import unittest
from pathlib import Path

def collapsed_sources():
    root = Path(__file__).resolve().parents[1]
    parts = []
    for pattern in ("*.tf", "templates/*.tftpl", "terraform.tfvars.example"):
        for path in sorted(root.glob(pattern)):
            parts.append(path.read_text())
    return re.sub(r"\s+", " ", "\n".join(parts))

class ExistingObjectsTest(unittest.TestCase):
    def test_odf_qe_objects_are_not_managed_resources(self):
        text = collapsed_sources()
        for forbidden in (
            'resource "ibm_resource_group"',
            'resource "ibm_cis"',
            'resource "ibm_cis_domain"',
            'resource "ibm_is_ssh_key"',
            'resource "ibm_is_image"',
            "ibm_is_vpc_peering",
            "odf-qe-vpc",
            "odf-qe-sg",
            "sn-20250917-02",
            "terraform import",
            'backend "',
        ):
            self.assertNotIn(forbidden, text)
        for required in (
            'data "ibm_resource_group" "odf_qe"',
            "name = var.resource_group_name",
            'default = "odf-qe"',
            'default = "ocs4-jenkins"',
            'default = "openshift-dev"',
            'default = "ibm-redhat-9-6-minimal-amd64-1"',
            'default = "bx2-4x16"',
            'default = "gklm_v51_linux_1.tar.gz"',
            'default = "ODF-QE-IBM-COS"',
            'hostname = "ocs-qe-gklm"',
        ):
            self.assertIn(required, text)
        self.assertNotIn('data "ibm_cis"', text)
        self.assertNotIn('resource "ibm_cis_dns_record"', text)

    def test_allowed_cidrs_reject_the_open_internet(self):
        raw = "\n".join(
            path.read_text()
            for path in sorted(Path(__file__).resolve().parents[1].glob("*.tf"))
        )
        block = raw.split('variable "allowed_cidrs"', 1)[1].split("\nvariable ", 1)[0]
        # allowed_cidrs is now the optional "extra sources" list: the operator's
        # own address comes from the detect_my_ip lookup, so an empty list is
        # legitimate. The open internet stays rejected here and in the
        # security group precondition that guards the merged list.
        self.assertIn("0.0.0.0/0", block)
        self.assertIn("::/0", block)
        self.assertNotIn("length(var.allowed_cidrs) > 0", block)

    def test_user_ids_example_and_gitignore(self):
        root = Path(__file__).resolve().parents[1]
        text = collapsed_sources()
        self.assertIn("^[A-Za-z0-9_]+$", text)
        self.assertIn('default = "sklmadmin"', text)
        self.assertIn('default = "sklmdb51"', text)
        example = (root / "terraform.tfvars.example").read_text()
        self.assertIn("CHANGE_ME", example)
        self.assertIn("203.0.113.10/32", example)
        self.assertNotIn("0.0.0.0/0", example)
        gitignore = (root / ".gitignore").read_text()
        self.assertIn("*.tfvars", gitignore)
        self.assertIn(".terraform/", gitignore)
        self.assertIn("*.tfstate", gitignore)

    def test_db2_admin_user_is_at_most_eight_characters(self):
        raw = "\n".join(
            path.read_text()
            for path in sorted(Path(__file__).resolve().parents[1].glob("*.tf"))
        )
        block = raw.split('variable "db2_admin_user"', 1)[1].split("\nvariable ", 1)[0]
        self.assertIn("length(var.db2_admin_user) <= 8", block)
        self.assertIn('default = "sklmdb51"', block)
        self.assertIn("^[A-Za-z0-9_]+$", block)

    def test_password_policy_is_stated_for_both_admin_passwords(self):
        root = Path(__file__).resolve().parents[1]
        raw = (root / "variables.tf").read_text()
        example = (root / "terraform.tfvars.example").read_text()
        for name in ("sklm_admin_password", "db2_admin_password"):
            block = raw.split(f'variable "{name}"', 1)[1].split("\nvariable ", 1)[0]
            self.assertIn(f"length(var.{name}) >= 8", block)
            self.assertIn(f"length(var.{name}) <= 20", block)
            self.assertIn('regexall("[A-Za-z]"', block)
            self.assertIn('regexall("[0-9]"', block)
            self.assertIn("[[:space:]]", block)
            self.assertIn("abc|bcd|cde", block)
            self.assertIn("|123|", block)
        self.assertIn("CHANGE_ME", example)
        self.assertIn("length 8 through 20", example)
        self.assertIn("at least 3 letters", example)
        self.assertIn("at least 2 digits", example)
        self.assertIn("no spaces", example)
        self.assertIn("no more than 2 sequential characters (abc, 123)", example)
        self.assertIn("sklm_admin_password  = \"CHANGE_ME\"", example)
        self.assertIn("db2_admin_password   = \"CHANGE_ME\"", example)
