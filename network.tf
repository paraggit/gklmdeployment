resource "ibm_is_vpc" "gklm" {
  name                      = "ocs-qe-gklm-vpc"
  resource_group            = data.ibm_resource_group.odf_qe.id
  address_prefix_management = "auto"
}

resource "ibm_is_public_gateway" "gklm" {
  name           = "ocs-qe-gklm-pgw"
  resource_group = data.ibm_resource_group.odf_qe.id
  vpc            = ibm_is_vpc.gklm.id
  zone           = var.zone
}

resource "ibm_is_subnet" "gklm" {
  name                     = "ocs-qe-gklm-subnet"
  resource_group           = data.ibm_resource_group.odf_qe.id
  vpc                      = ibm_is_vpc.gklm.id
  zone                     = var.zone
  total_ipv4_address_count = 256
  public_gateway           = ibm_is_public_gateway.gklm.id
}

resource "ibm_is_security_group" "gklm" {
  name           = "ocs-qe-gklm-sg"
  resource_group = data.ibm_resource_group.odf_qe.id
  vpc            = ibm_is_vpc.gklm.id
}

resource "ibm_is_security_group_rule" "ingress" {
  for_each  = local.gklm_ingress
  group     = ibm_is_security_group.gklm.id
  direction = "inbound"
  remote    = each.value.cidr

  tcp {
    port_min = each.value.port
    port_max = each.value.port
  }
}

resource "ibm_is_security_group_rule" "egress" {
  group     = ibm_is_security_group.gklm.id
  direction = "outbound"
  remote    = "0.0.0.0/0"
}
