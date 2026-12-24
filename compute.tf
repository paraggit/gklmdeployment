resource "ibm_is_instance" "gklm" {
  name           = "ocs-qe-gklm"
  vpc            = ibm_is_vpc.gklm.id
  zone           = var.zone
  profile        = var.instance_profile
  image          = data.ibm_is_image.rhel.id
  keys           = [data.ibm_is_ssh_key.primary.id, data.ibm_is_ssh_key.shared.id]
  resource_group = data.ibm_resource_group.odf_qe.id
  user_data = templatefile("${path.module}/templates/cloud-init.yaml.tftpl", {
    hostname = local.hostname
    # Written from user_data as well, so a guest still gets the keys if the
    # provider's own injection does not reach cloud-init.
    ssh_public_keys = [
      data.ibm_is_ssh_key.primary.public_key,
      data.ibm_is_ssh_key.shared.public_key,
    ]
  })

  primary_network_interface {
    name            = "ocs-qe-gklm-nic"
    subnet          = ibm_is_subnet.gklm.id
    security_groups = [ibm_is_security_group.gklm.id]
  }

  boot_volume {
    name = "ocs-qe-gklm-boot"
    size = 100
  }
}

resource "ibm_is_floating_ip" "gklm" {
  name           = "ocs-qe-gklm-fip"
  target         = ibm_is_instance.gklm.primary_network_interface[0].id
  resource_group = data.ibm_resource_group.odf_qe.id
}
