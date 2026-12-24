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

  # Fail here rather than building a guest no one can reach. An empty list
  # means the lookup returned nothing usable and allowed_cidrs did not cover
  # it; public_ports is the other way to be reachable, so either will do.
  #
  # 0.0.0.0/0 still must not arrive through allowed_cidrs. Going public is
  # allowed, but only by naming the ports in public_ports, never by widening a
  # CIDR list that exists for individual operators.
  lifecycle {
    precondition {
      condition = (
        (length(local.ingress_cidrs) > 0 || length(var.public_ports) > 0) &&
        !contains(local.ingress_cidrs, "0.0.0.0/0") &&
        !contains(local.ingress_cidrs, "::/0")
      )
      error_message = "No usable ingress. Set detect_my_ip = true with a reachable ip_lookup_url, list your address in allowed_cidrs, or name ports in public_ports. The open internet may be opened only through public_ports."
    }
  }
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
