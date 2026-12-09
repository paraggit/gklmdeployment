data "ibm_resource_group" "odf_qe" {
  name = var.resource_group_name
}

data "ibm_cis" "odf_qe" {
  name = var.cis_instance_name
}

data "ibm_cis_domain" "zone" {
  cis_id = data.ibm_cis.odf_qe.id
  domain = var.dns_zone
}

data "ibm_is_ssh_key" "primary" {
  name = var.ssh_key_name
}

data "ibm_is_ssh_key" "shared" {
  name = var.shared_ssh_key_name
}

data "ibm_is_image" "rhel" {
  name = var.image_name
}
