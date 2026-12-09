resource "ibm_cis_dns_record" "gklm" {
  cis_id    = data.ibm_cis.odf_qe.id
  domain_id = data.ibm_cis_domain.zone.domain_id
  name      = var.dns_record_name
  type      = "A"
  content   = ibm_is_floating_ip.gklm.address
  ttl       = 300
  proxied   = false
}
