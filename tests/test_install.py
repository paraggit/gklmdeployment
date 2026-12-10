import os
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

FQDN = "gklm.example.test"

SAMPLE_RESPONSE = """<?xml version='1.0' encoding='UTF-8'?>
<agent-input>
  <server>
    <repository location='/disk1/im'/>
    <repository location='/disk1/'/>
  </server>
  <data key='user.DB2_ADMIN_ID,com.ibm.gklm51.db2.lin.ofng' value='old'/>
  <data key='user.DB2_INSTANCE,com.ibm.gklm51.db2.lin.ofng' value='old'/>
  <data key='user.DB2_ADMIN_PWD,com.ibm.gklm51.db2.lin.ofng' value='old'/>
  <data key='user.CONFIRM_PASSWORD,com.ibm.gklm51.db2.lin.ofng' value='old'/>
  <data key='user.DB2_DB_HOME,com.ibm.gklm51.db2.lin.ofng' value='/home/old'/>
  <data key='user.DB2_DB_LHOME,com.ibm.gklm51.db2.lin.ofng' value='/home/old'/>
  <data key='user.DB2_ADMIN_GRP,com.ibm.gklm51.db2.lin.ofng' value='old'/>
  <data key='user.SKLM_ADMIN_USER,com.ibm.gklm51.linux' value='old'/>
  <data key='user.SKLM_ADMIN_PASSWORD,com.ibm.gklm51.linux' value='old'/>
  <data key='user.SKLM_ADMIN_CONF_PWD,com.ibm.gklm51.linux' value='old'/>
  <data key='user.IS_SILENT_MODE,com.ibm.gklm51.linux' value='false'/>
  <data key='user.SKLM_APP_PORT,com.ibm.gklm51.linux' value='9443'/>
</agent-input>
"""


def _write_executable(path, body):
    path.write_text(textwrap.dedent(body))
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _run_rendered_install(root, *, previous_reboot):
    """Run the install script with the TCP probe pointed at a closed port."""
    repo = Path(__file__).resolve().parents[1]
    opt = root / "opt"
    logs = root / "logs"
    bindir = root / "bin"
    marker = root / "selinux-marker"
    procstat = root / "procstat"
    hostname = root / "hostname"
    shutdown_log = root / "shutdown.log"
    for path in (opt / "disk1" / "im" / "tools", logs, bindir):
        path.mkdir(parents=True)
    (opt / "disk1" / "SKLM_Silent_Linux_Resp.xml").write_text(SAMPLE_RESPONSE)
    _write_executable(
        opt / "disk1" / "im" / "tools" / "imcl",
        """\
        #!/bin/bash
        printf 'encvalue\\n'
        """,
    )
    _write_executable(
        opt / "disk1" / "silent_install.sh",
        """\
        #!/bin/bash
        exit 0
        """,
    )
    _write_executable(
        bindir / "stat",
        """\
        #!/bin/bash
        if [ "$1" = "-c" ] && [ "$2" = "%Y" ]; then
          python3 -c 'import os,sys; print(int(os.stat(sys.argv[1]).st_mtime))' "$3"
          exit 0
        fi
        exit 1
        """,
    )
    _write_executable(
        bindir / "hostnamectl",
        f"""\
        #!/bin/bash
        printf '%s\\n' '{FQDN}'
        """,
    )
    _write_executable(
        bindir / "shutdown",
        f"""\
        #!/bin/bash
        printf '%s\\n' "$*" >> '{shutdown_log}'
        exit 0
        """,
    )
    marker.write_text("")
    os.utime(marker, (1000, 1000))
    procstat.write_text("btime 5000\n")
    hostname.write_text(FQDN + "\n")
    (logs / "native.log").write_text("A system reboot is required. restartRequired=\"true\"\n")
    if previous_reboot:
        marker_file = opt / "reboot-required"
        marker_file.write_text("")
        os.utime(marker_file, (1000, 1000))

    script = (repo / "templates" / "install-gklm.sh.tftpl").read_text()
    script = script.replace("$${", "${")
    script = script.replace("ROOT=/opt/gklm-install", f"ROOT={opt}")
    script = script.replace("/var/lib/gklm-selinux-reboot-done", str(marker))
    script = script.replace("/proc/stat", str(procstat))
    script = script.replace("/etc/hostname", str(hostname))
    script = script.replace("/var/ibm/InstallationManager/logs", str(logs))
    script = script.replace("127.0.0.1/9443", "127.0.0.1/1")
    script_path = root / "install.sh"
    script_path.write_text(script)
    env = os.environ.copy()
    env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
    env.update(
        {
            "SKLM_ADMIN_USER": "SKLMAdmin",
            "SKLM_ADMIN_PASSWORD": "sklm-secret",
            "DB2_ADMIN_USER": "sklmdb51",
            "DB2_ADMIN_PASSWORD": "db2-secret",
        }
    )
    result = subprocess.run(
        ["bash", str(script_path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    return result, shutdown_log, opt / "install-complete"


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

    def test_stale_reboot_log_does_not_succeed_after_reboot(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, install_complete = _run_rendered_install(
                Path(tmp), previous_reboot=True
            )
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            self.assertIn("TCP 9443 is still closed after the Db2 reboot", result.stderr)
            self.assertFalse(shutdown_log.exists(), "scheduled another reboot")
            self.assertFalse(install_complete.exists())

    def test_first_closed_port_still_schedules_one_reboot(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, install_complete = _run_rendered_install(
                Path(tmp), previous_reboot=False
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(shutdown_log.read_text().strip(), "-r +1")
            self.assertFalse(install_complete.exists())
