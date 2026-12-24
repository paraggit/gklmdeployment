import re
import unittest
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def var_block(name):
    raw = (root() / "variables.tf").read_text()
    return raw.split(f'variable "{name}"', 1)[1].split("\nvariable ", 1)[0]


# Db2 is stricter than GKLM. CTGKM9116E, seen on the guest:
#   "Db2 password must contain only alphanumeric or any of the following
#    special characters @ ~ + _ : /"
DB2_ALLOWED = set("abcdefghijklmnopqrstuvwxyz"
                  "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                  "0123456789"
                  "@~+_:/")


class Db2PasswordCharsetTest(unittest.TestCase):
    def test_db2_password_is_restricted_to_the_db2_charset(self):
        block = var_block("db2_admin_password")
        self.assertIn("A-Za-z0-9@~+_:/", block,
                      "db2_admin_password must reject characters Db2 refuses")

    def test_db2_block_still_enforces_the_shared_rules(self):
        block = var_block("db2_admin_password")
        self.assertIn("length(var.db2_admin_password) >= 8", block)
        self.assertIn("length(var.db2_admin_password) <= 20", block)
        self.assertIn('regexall("[A-Za-z]"', block)
        self.assertIn('regexall("[0-9]"', block)
        self.assertIn("abc|bcd|cde", block)

    def test_sklm_password_keeps_the_wider_gklm_charset(self):
        # Only Db2 has the narrow rule; do not over-restrict the GKLM admin.
        block = var_block("sklm_admin_password")
        self.assertNotIn("A-Za-z0-9@~+_:/", block)

    def test_configured_db2_password_satisfies_the_db2_charset(self):
        tfvars = root() / "terraform.tfvars"
        if not tfvars.exists():
            self.skipTest("no terraform.tfvars")
        text = tfvars.read_text()
        m = re.search(r'^\s*db2_admin_password\s*=\s*"([^"]*)"', text, re.M)
        if not m:
            self.skipTest("db2_admin_password not set")
        pw = m.group(1)
        bad = sorted(set(pw) - DB2_ALLOWED)
        self.assertEqual(bad, [], f"Db2 rejects these characters: {bad}")

    def test_configured_db2_password_meets_length_and_content_rules(self):
        tfvars = root() / "terraform.tfvars"
        if not tfvars.exists():
            self.skipTest("no terraform.tfvars")
        m = re.search(r'^\s*db2_admin_password\s*=\s*"([^"]*)"',
                      tfvars.read_text(), re.M)
        if not m:
            self.skipTest("db2_admin_password not set")
        pw = m.group(1)
        self.assertTrue(8 <= len(pw) <= 20, f"length {len(pw)}")
        self.assertGreaterEqual(len(re.findall(r"[A-Za-z]", pw)), 3)
        self.assertGreaterEqual(len(re.findall(r"[0-9]", pw)), 2)
        self.assertNotRegex(pw, r"\s")
        self.assertTrue(set(pw) & set("@~+_:/"), "needs one allowed special")
        low = pw.lower()
        runs = [low[i:i + 3] for i in range(len(low) - 2)]
        for r in runs:
            if r.isalpha() or r.isdigit():
                a, b, c = (ord(x) for x in r)
                self.assertFalse(b == a + 1 and c == b + 1,
                                 f"sequential run {r!r} is rejected by GKLM")
            self.assertFalse(r[0] == r[1] == r[2],
                             f"three repeated characters {r!r} are rejected")


if __name__ == "__main__":
    unittest.main()
