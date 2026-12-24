# Publishes the GKLM admin endpoint on a port that a corporate HTTP proxy will
# tunnel to. See variable "admin_proxy_port" for why 9443 is not usable from
# the Jenkins runners, and templates/admin-proxy.sh.tftpl for what is installed.
#
# Separate from the install resources on purpose: it must not re-run when a
# password rotates, and re-running it must never disturb an installed GKLM.
resource "null_resource" "gklm_admin_proxy" {
  count = var.admin_proxy_port == 0 ? 0 : 1

  depends_on = [null_resource.gklm_install_after_reboot]

  triggers = {
    instance_id = ibm_is_instance.gklm.id
    proxy_port  = var.admin_proxy_port
    script      = filesha256("${path.module}/templates/admin-proxy.sh.tftpl")
  }

  connection {
    host        = ibm_is_floating_ip.gklm.address
    user        = "root"
    private_key = file(var.ssh_private_key_path)
    timeout     = "10m"
    script_path = "/root/terraform_%RAND%.sh"
  }

  provisioner "file" {
    content = templatefile("${path.module}/templates/admin-proxy.sh.tftpl", {
      proxy_port = var.admin_proxy_port
    })
    destination = "/root/gklm-admin-proxy.sh"
  }

  provisioner "remote-exec" {
    inline = ["/bin/bash /root/gklm-admin-proxy.sh"]
  }
}

# Removing the forwarder is left to the guest rather than a destroy-time
# provisioner, which may not reference var.ssh_private_key_path for its
# connection. Setting admin_proxy_port = 0 closes the security group rule, so
# the port stops being reachable; to take the units off the host as well:
#
#   systemctl disable --now gklm-admin-proxy.socket
#   rm -f /etc/systemd/system/gklm-admin-proxy.{socket,service}
#   systemctl daemon-reload
