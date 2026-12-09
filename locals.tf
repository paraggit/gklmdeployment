locals {
  fqdn = "${var.dns_record_name}.${var.dns_zone}"

  gklm_ingress = {
    for pair in setproduct(var.allowed_cidrs, [22, 9443, 5696]) :
    "${pair[0]}-${pair[1]}" => {
      cidr = pair[0]
      port = pair[1]
    }
  }
}
