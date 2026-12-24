locals {
  hostname = "ocs-qe-gklm"

  detected_raw = var.detect_my_ip ? trimspace(data.http.my_ip[0].response_body) : ""

  # Accept the body only when it is a bare, well formed IPv4 literal. A captive
  # portal or an error page must never become a security group rule, and
  # cidrnetmask rejects an octet above 255 that the shape alone would allow.
  detected_ip = (
    local.detected_raw != "" &&
    can(regex("^([0-9]{1,3}\\.){3}[0-9]{1,3}$", local.detected_raw)) &&
    can(cidrnetmask("${local.detected_raw}/32"))
  ) ? local.detected_raw : ""

  detected_cidrs = local.detected_ip == "" ? [] : ["${local.detected_ip}/32"]

  ingress_cidrs = distinct(concat(local.detected_cidrs, var.allowed_cidrs))

  # Ports an operator needs: SSH for the provisioners, the admin UI, and KMIP.
  admin_ports = [22, 9443, 5696]

  # The forwarder in admin-proxy.tf, empty when it is switched off. Kept apart
  # from admin_ports because it is not a port GKLM itself serves: it is the
  # 9443 endpoint republished where a corporate proxy will CONNECT to it.
  proxy_ports = var.admin_proxy_port == 0 ? [] : [var.admin_proxy_port]

  # merge rather than concat: a CIDR that is both an admin source and a KMIP
  # client produces the same key twice, and for_each rejects a duplicate.
  gklm_ingress = merge(
    {
      for pair in setproduct(local.ingress_cidrs, local.admin_ports) :
      "${pair[0]}-${pair[1]}" => {
        cidr = pair[0]
        port = pair[1]
      }
    },
    {
      for cidr in var.kmip_client_cidrs :
      "${cidr}-5696" => {
        cidr = cidr
        port = 5696
      }
    },
    # The admin forwarder, for the same sources as the endpoint it fronts.
    # ingress_cidrs never holds 0.0.0.0/0, so these keys cannot collide with
    # the public_ports rule for the same port.
    {
      for pair in setproduct(local.ingress_cidrs, local.proxy_ports) :
      "${pair[0]}-${pair[1]}" => {
        cidr = pair[0]
        port = pair[1]
      }
    },
    # Open to everyone. A port listed here makes the per address rules for that
    # same port redundant rather than conflicting: the keys differ by CIDR, and
    # the widest rule is the one that decides.
    {
      for port in var.public_ports :
      "0.0.0.0/0-${port}" => {
        cidr = "0.0.0.0/0"
        port = port
      }
    },
  )
}
