import re
import unittest
from pathlib import Path


def install_tf():
    return (Path(__file__).resolve().parents[1] / "install.tf").read_text()


class SystemdHomeTest(unittest.TestCase):
    """systemd does not export HOME for a root service started with
    systemd-run. Without it db2prereqcheck reports

        DBT6327E  ... failed to verify the free space of the Home Directory

    and exits non-zero, which GKLM's preReqCheckLinux.sh turns into
    "Db2 pre-requisite check - FAILED" and the install aborts. Verified on the
    guest: HOME unset reproduces DBT6327E, HOME=/root exits 0.
    """

    def test_every_systemd_run_sets_home(self):
        text = install_tf()
        runs = [m.start() for m in re.finditer(r"systemd-run", text)]
        self.assertGreaterEqual(len(runs), 2, "expected both install runs")
        for start in runs:
            # The invocation is a line-continued block; look at what follows.
            block = text[start:start + 800]
            self.assertIn(
                "Environment=HOME=/root", block,
                "each systemd-run must set HOME or db2prereqcheck fails",
            )

    def test_home_is_set_before_the_command(self):
        text = install_tf()
        for m in re.finditer(r"systemd-run", text):
            block = text[m.start():m.start() + 800]
            home = block.index("Environment=HOME=/root")
            cmd = block.index("/bin/bash -c")
            self.assertLess(home, cmd, "HOME must be a unit property, not an argument")


if __name__ == "__main__":
    unittest.main()
