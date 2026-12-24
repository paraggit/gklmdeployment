resource "null_resource" "gklm_install" {
  depends_on = [
    ibm_is_floating_ip.gklm,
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
    # The provisioner script holds the passwords. /root is mode 0700, so a
    # 0644 script is not readable by other users the way /tmp is.
    script_path = "/root/terraform_%RAND%.sh"
  }

  # Cloud-init runs shutdown -r now. Poll from here so a reboot drops one
  # short SSH attempt instead of the Terraform session.
  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = "bash \"${path.module}/scripts/gklm-wait.sh\""
    environment = {
      HOST          = ibm_is_floating_ip.gklm.address
      KEY           = var.ssh_private_key_path
      MODE          = "selinux"
      ATTEMPTS      = "180"
      SLEEP_SECONDS = "10"
    }
  }

  provisioner "remote-exec" {
    inline = ["mkdir -p /opt/gklm-install"]
  }

  # Pull the archive from COS in-region. Resumable, retried, and checksummed,
  # unlike a file provisioner pushing several gigabytes over SSH.
  provisioner "remote-exec" {
    inline = [<<-EOT
      set -eu
      umask 077
      mkdir -p /opt/gklm-install
      archive=/opt/gklm-install/gklm_v51_linux_1.tar.gz
      want='${lower(var.installer_sha256)}'

      if [ -f "$archive" ] && [ "$(sha256sum "$archive" | cut -d' ' -f1)" = "$want" ]; then
        echo "installer archive already present and verified"
        exit 0
      fi

      token='${jsondecode(data.http.iam_token.response_body).access_token}'
      url="https://${var.installer_cos_endpoint}/${var.installer_cos_bucket}/${var.installer_cos_object}"

      # A complete-but-wrong file cannot be resumed past its end, so start over.
      remote_size=$(curl -fsSI -H "Authorization: Bearer $token" "$url" \
        | awk 'tolower($1) ~ /content-length/ {print $2}' | tr -d '\r')
      local_size=$(stat -c %s "$archive" 2>/dev/null || echo 0)
      if [ -n "$remote_size" ] && [ "$local_size" -ge "$remote_size" ]; then
        rm -f "$archive"
      fi

      curl -fSL -C - --retry 5 --retry-delay 10 --retry-connrefused \
        -H "Authorization: Bearer $token" -o "$archive" "$url"

      got=$(sha256sum "$archive" | cut -d' ' -f1)
      if [ "$got" != "$want" ]; then
        echo "installer checksum mismatch: got $got, want $want" >&2
        rm -f "$archive"
        exit 1
      fi
      echo "installer archive downloaded and verified"
    EOT
    ]
  }

  provisioner "file" {
    content     = templatefile("${path.module}/templates/install-gklm.sh.tftpl", {})
    destination = "/opt/gklm-install/install-gklm.sh"
  }

  # Start the silent install detached. It can run for more than an hour.
  provisioner "remote-exec" {
    inline = [<<-EOT
      set -eu
      export SKLM_ADMIN_USER='${var.sklm_admin_user}'
      export SKLM_ADMIN_PASSWORD='${replace(var.sklm_admin_password, "'", "'\"'\"'")}'
      export DB2_ADMIN_USER='${var.db2_admin_user}'
      export DB2_ADMIN_PASSWORD='${replace(var.db2_admin_password, "'", "'\"'\"'")}'
      umask 077
      declare -p SKLM_ADMIN_USER SKLM_ADMIN_PASSWORD DB2_ADMIN_USER DB2_ADMIN_PASSWORD > /root/gklm-install.env
      chmod 600 /root/gklm-install.env
      mkdir -p /opt/gklm-install
      rm -f /opt/gklm-install/install-status /opt/gklm-install/second-run
      unit="gklm-silent-install-$(date +%s)"
      printf '%s\n' "$unit" > /opt/gklm-install/install.unit
      date +%s > /opt/gklm-install/run-started
      systemd-run --unit="$unit" \
        -p UMask=0077 \
        -p StandardInput=null \
        -p Environment=HOME=/root \
        -p StandardOutput=append:/opt/gklm-install/install.log \
        -p StandardError=append:/opt/gklm-install/install.log \
        /bin/bash -c 'set -a; . /root/gklm-install.env; set +a; /bin/bash /opt/gklm-install/install-gklm.sh; rc=$?; umask 077; printf "%s\n" "$rc" > /opt/gklm-install/install-status; exit "$rc"'
    EOT
    ]
  }

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = "bash \"${path.module}/scripts/gklm-wait.sh\""
    environment = {
      HOST          = ibm_is_floating_ip.gklm.address
      KEY           = var.ssh_private_key_path
      MODE          = "either"
      ATTEMPTS      = "480"
      SLEEP_SECONDS = "30"
    }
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
    script_path = "/root/terraform_%RAND%.sh"
  }

  # Wait until the first run has written a marker. Do not assume it finished
  # after a fixed sleep. Then, if a reboot was requested, wait until this boot
  # is newer than that marker before starting the installer again.
  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = "bash \"${path.module}/scripts/gklm-wait.sh\""
    environment = {
      HOST          = ibm_is_floating_ip.gklm.address
      KEY           = var.ssh_private_key_path
      MODE          = "either"
      ATTEMPTS      = "480"
      SLEEP_SECONDS = "30"
    }
  }

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = "bash \"${path.module}/scripts/gklm-wait.sh\""
    environment = {
      HOST          = ibm_is_floating_ip.gklm.address
      KEY           = var.ssh_private_key_path
      MODE          = "reboot"
      ATTEMPTS      = "180"
      SLEEP_SECONDS = "10"
    }
  }

  provisioner "remote-exec" {
    inline = [<<-EOT
      set -eu
      if [ -f /opt/gklm-install/install-complete ]; then
        rm -f /opt/gklm-install/second-run
        exit 0
      fi
      if [ ! -f /opt/gklm-install/reboot-required ]; then
        echo "GKLM install did not ask for a reboot" >&2
        exit 1
      fi
      req_epoch=$(stat -c %Y /opt/gklm-install/reboot-required)
      boot_epoch=$(awk '/^btime / {print $2}' /proc/stat)
      if [ "$boot_epoch" -lt "$req_epoch" ]; then
        echo "Db2 reboot has not finished" >&2
        exit 1
      fi
      export SKLM_ADMIN_USER='${var.sklm_admin_user}'
      export SKLM_ADMIN_PASSWORD='${replace(var.sklm_admin_password, "'", "'\"'\"'")}'
      export DB2_ADMIN_USER='${var.db2_admin_user}'
      export DB2_ADMIN_PASSWORD='${replace(var.db2_admin_password, "'", "'\"'\"'")}'
      umask 077
      declare -p SKLM_ADMIN_USER SKLM_ADMIN_PASSWORD DB2_ADMIN_USER DB2_ADMIN_PASSWORD > /root/gklm-install.env
      chmod 600 /root/gklm-install.env
      mkdir -p /opt/gklm-install
      rm -f /opt/gklm-install/install-status
      unit="gklm-silent-install-$(date +%s)"
      printf '%s\n' "$unit" > /opt/gklm-install/install.unit
      date +%s > /opt/gklm-install/run-started
      systemd-run --unit="$unit" \
        -p UMask=0077 \
        -p StandardInput=null \
        -p Environment=HOME=/root \
        -p StandardOutput=append:/opt/gklm-install/install.log \
        -p StandardError=append:/opt/gklm-install/install.log \
        /bin/bash -c 'set -a; . /root/gklm-install.env; set +a; /bin/bash /opt/gklm-install/install-gklm.sh; rc=$?; umask 077; printf "%s\n" "$rc" > /opt/gklm-install/install-status; exit "$rc"'
      touch /opt/gklm-install/second-run
    EOT
    ]
  }

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = "bash \"${path.module}/scripts/gklm-wait.sh\""
    environment = {
      HOST          = ibm_is_floating_ip.gklm.address
      KEY           = var.ssh_private_key_path
      MODE          = "followup"
      ATTEMPTS      = "480"
      SLEEP_SECONDS = "30"
    }
  }
}
