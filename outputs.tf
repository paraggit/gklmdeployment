output "fqdn" {
  value = local.fqdn
}

output "floating_ip" {
  value = ibm_is_floating_ip.gklm.address
}

output "private_ip" {
  value = ibm_is_instance.gklm.primary_network_interface[0].primary_ipv4_address
}

output "ui_url" {
  value = "https://${local.fqdn}:9443"
}

output "kmip_endpoint" {
  value = "${local.fqdn}:5696"
}
