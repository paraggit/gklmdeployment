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


def _run_rendered_install(root, *, previous_reboot, log_text=None, already_installed=False, stored_password="old"):
    """Run the install script with the TCP probe pointed at a closed port."""
    repo = Path(__file__).resolve().parents[1]
    opt = root / "opt"
    logs = root / "logs"
    bindir = root / "bin"
    marker = root / "selinux-marker"
    procstat = root / "procstat"
    hostname = root / "hostname"
    shutdown_log = root / "shutdown.log"
    silent_log = root / "silent-invoked"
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
        f"""\
        #!/bin/bash
        touch '{silent_log}'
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
    if log_text is None:
        log_text = "A system reboot is required. restartRequired=\"true\"\n"
    (logs / "native.log").write_text(log_text)
    if already_installed:
        (opt / "install-complete").write_text("")
        (opt / "response.xml").write_text(SAMPLE_RESPONSE.replace("value='old'", f"value='{stored_password}'"))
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
    return result, shutdown_log, opt / "install-complete", silent_log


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
        # The archive comes from COS now, not an SSH upload.
        self.assertIn("var.installer_cos_bucket", install)
        self.assertIn("var.installer_sha256", install)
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
            result, shutdown_log, install_complete, silent_log = _run_rendered_install(
                Path(tmp), previous_reboot=True
            )
            self.assertTrue(silent_log.exists())
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            self.assertIn("TCP 9443 is still closed after the Db2 reboot", result.stderr)
            self.assertFalse(shutdown_log.exists(), "scheduled another reboot")
            self.assertFalse(install_complete.exists())

    def test_first_closed_port_still_schedules_one_reboot(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, install_complete, _silent_log = _run_rendered_install(
                Path(tmp), previous_reboot=False
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(shutdown_log.read_text().strip(), "-r +1")
            self.assertFalse(install_complete.exists())

    def test_negative_reboot_sentence_does_not_schedule_shutdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, install_complete, _silent_log = _run_rendered_install(
                Path(tmp),
                previous_reboot=False,
                log_text="reboot is not required\n",
            )
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            self.assertIn("did not ask for a reboot", result.stderr)
            self.assertFalse(shutdown_log.exists())
            self.assertFalse(install_complete.exists())

    def test_restart_true_schedules_one_reboot(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, install_complete, _silent_log = _run_rendered_install(
                Path(tmp),
                previous_reboot=False,
                log_text='restart="true"\n',
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(shutdown_log.read_text().strip(), "-r +1")
            self.assertFalse(install_complete.exists())

    def test_already_installed_rejects_a_different_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, _install_complete, silent_log = _run_rendered_install(
                Path(tmp),
                previous_reboot=False,
                already_installed=True,
                stored_password="old",
            )
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            self.assertIn("already installed", result.stderr)
            self.assertIn("re-running the installer is not how passwords are rotated", result.stderr)
            self.assertFalse(silent_log.exists())
            self.assertFalse(shutdown_log.exists())

    def test_already_installed_accepts_the_same_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, shutdown_log, install_complete, silent_log = _run_rendered_install(
                Path(tmp),
                previous_reboot=False,
                already_installed=True,
                stored_password="encvalue",
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertFalse(silent_log.exists())
            self.assertFalse(shutdown_log.exists())
            self.assertTrue(install_complete.exists())

    def test_install_waits_with_a_new_ssh_connection_each_attempt(self):
        root = Path(__file__).resolve().parents[1]
        install = (root / "install.tf").read_text()
        waiter = (root / "scripts" / "gklm-wait.sh").read_text()
        self.assertIn('script_path = "/root/terraform_%RAND%.sh"', install)
        self.assertNotIn("sleep 180", install)
        self.assertNotIn("/tmp/terraform", install)
        self.assertIn("systemd-run", install)
        self.assertLess(install.index('MODE          = "selinux"'), install.index('provisioner "file"'))
        for mode in ("either", "reboot", "followup"):
            self.assertIn(f'MODE          = "{mode}"', install)
        self.assertIn("hostnamectl --static", waiter)
        self.assertIn("stat -c %Y", waiter)
        self.assertIn("exit 2", waiter)
        self.assertNotIn("set -e", waiter)

        def run_wait(mode, ssh_body):
            with tempfile.TemporaryDirectory() as tmp:
                bindir = Path(tmp) / "bin"
                bindir.mkdir()
                log = Path(tmp) / "ssh.log"
                _write_executable(bindir / "ssh", f"#!/bin/bash\ncat >/dev/null\n{ssh_body}\n")
                env = os.environ.copy()
                env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
                env.update(
                    {
                        "HOST": "203.0.113.10",
                        "KEY": str(Path(tmp) / "id_rsa"),
                        "MODE": mode,
                        "ATTEMPTS": "4",
                        "SLEEP_SECONDS": "0",
                        "SSH_LOG": str(log),
                    }
                )
                result = subprocess.run(
                    ["bash", str(root / "scripts" / "gklm-wait.sh")],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                attempts = log.read_text().count("\n") if log.exists() else 0
                return result, attempts

        failed_then_ok = r"""
printf 'x\n' >> "$SSH_LOG"
count=$(wc -l < "$SSH_LOG")
if [ "$count" -lt 2 ]; then exit 1; fi
exit 0
"""
        result, attempts = run_wait("selinux", failed_then_ok)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(attempts, 2)

        hard_fail = "printf 'x\\n' >> \"$SSH_LOG\"\nexit 2\n"
        result, attempts = run_wait("either", hard_fail)
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        self.assertIn("detached GKLM install failed", result.stderr)
        self.assertEqual(attempts, 1)

        result, attempts = run_wait("followup", "printf 'x\\n' >> \"$SSH_LOG\"\nexit 10\n")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(attempts, 1)
