output "floating_ip" {
  value = ibm_is_floating_ip.gklm.address
}

output "private_ip" {
  value = ibm_is_instance.gklm.primary_network_interface[0].primary_ipv4_address
}

output "ui_url" {
  value = "https://${ibm_is_floating_ip.gklm.address}:9443"
}

output "kmip_endpoint" {
  value = "${ibm_is_floating_ip.gklm.address}:5696"
}

# What ocs-ci should carry in GKLM_ENDPOINT and GKLM_ADMIN_PORT. Not 9443
# whenever the forwarder is on: a runner behind squid.corp.redhat.com cannot
# open that port. See variable "admin_proxy_port".
output "admin_api_endpoint" {
  value = "${ibm_is_floating_ip.gklm.address}:${var.admin_proxy_port == 0 ? 9443 : var.admin_proxy_port}"
}
