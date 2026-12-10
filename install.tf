resource "null_resource" "gklm_install" {
  depends_on = [
    ibm_is_floating_ip.gklm,
    ibm_cis_dns_record.gklm,
  ]

  triggers = {
    instance_id         = ibm_is_instance.gklm.id
    sklm_admin_password = sha256(var.sklm_admin_password)
    db2_admin_password  = sha256(var.db2_admin_password)
  }

  connection {
    host        = ibm_is_floating_ip.gklm.address
    user        = "root"
    private_key = file(var.ssh_private_key_path)
    timeout     = "10m"
  }

  provisioner "remote-exec" {
    inline = [<<-EOT
      set -eu
      i=0
      while [ "$i" -lt 180 ]; do
        if [ -f /var/lib/gklm-selinux-reboot-done ]; then
          marker_epoch=$(stat -c %Y /var/lib/gklm-selinux-reboot-done)
          boot_epoch=$(awk '/^btime / {print $2}' /proc/stat)
          hn=$(hostnamectl --static)
          etc_hn=$(tr -d '[:space:]' < /etc/hostname)
          hostname_ok=0
          case "$hn" in
            *.*) hostname_ok=1 ;;
          esac
          if [ "$boot_epoch" -ge "$marker_epoch" ] && [ "$hostname_ok" -eq 1 ] && [ "$hn" = "$etc_hn" ]; then
            break
          fi
        fi
        i=$((i + 1))
        sleep 10
      done
      if [ ! -f /var/lib/gklm-selinux-reboot-done ]; then
        echo "timed out waiting for /var/lib/gklm-selinux-reboot-done" >&2
        exit 1
      fi
      marker_epoch=$(stat -c %Y /var/lib/gklm-selinux-reboot-done)
      boot_epoch=$(awk '/^btime / {print $2}' /proc/stat)
      hn=$(hostnamectl --static)
      etc_hn=$(tr -d '[:space:]' < /etc/hostname)
      case "$hn" in
        *.*) ;;
        *)
          echo "timed out waiting for the FQDN hostname" >&2
          exit 1
          ;;
      esac
      if [ "$boot_epoch" -lt "$marker_epoch" ] || [ "$hn" != "$etc_hn" ]; then
        echo "timed out waiting for the SELinux reboot to finish" >&2
        exit 1
      fi
      mkdir -p /opt/gklm-install
    EOT
    ]
  }

  provisioner "file" {
    source      = var.installer_tar
    destination = "/opt/gklm-install/gklm_v51_linux_1.tar.gz"
  }

  provisioner "file" {
    content     = templatefile("${path.module}/templates/install-gklm.sh.tftpl", {})
    destination = "/opt/gklm-install/install-gklm.sh"
  }

  provisioner "remote-exec" {
    inline = [<<-EOT
      export SKLM_ADMIN_USER='${var.sklm_admin_user}'
      export SKLM_ADMIN_PASSWORD='${replace(var.sklm_admin_password, "'", "'\"'\"'")}'
      export DB2_ADMIN_USER='${var.db2_admin_user}'
      export DB2_ADMIN_PASSWORD='${replace(var.db2_admin_password, "'", "'\"'\"'")}'
      bash /opt/gklm-install/install-gklm.sh
    EOT
    ]
  }
}

resource "null_resource" "gklm_install_after_reboot" {
  depends_on = [null_resource.gklm_install]

  triggers = {
    instance_id         = ibm_is_instance.gklm.id
    sklm_admin_password = sha256(var.sklm_admin_password)
    db2_admin_password  = sha256(var.db2_admin_password)
  }

  connection {
    host        = ibm_is_floating_ip.gklm.address
    user        = "root"
    private_key = file(var.ssh_private_key_path)
    timeout     = "10m"
  }

  # shutdown -r +1 needs a minute, then the guest has to boot. Wait here, on
  # the machine running Terraform, so this SSH session is not the one rebooted.
  provisioner "local-exec" {
    command = "sleep 180"
  }

  provisioner "remote-exec" {
    inline = [<<-EOT
      if [ -f /opt/gklm-install/reboot-required ] && [ ! -f /opt/gklm-install/install-complete ]; then
        export SKLM_ADMIN_USER='${var.sklm_admin_user}'
        export SKLM_ADMIN_PASSWORD='${replace(var.sklm_admin_password, "'", "'\"'\"'")}'
        export DB2_ADMIN_USER='${var.db2_admin_user}'
        export DB2_ADMIN_PASSWORD='${replace(var.db2_admin_password, "'", "'\"'\"'")}'
        bash /opt/gklm-install/install-gklm.sh
      fi
    EOT
    ]
  }
}
