data "ibm_resource_group" "odf_qe" {
  name = var.resource_group_name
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

data "ibm_resource_instance" "cos" {
  name    = var.cos_instance_name
  service = "cloud-object-storage"
}

# A short-lived bearer token for the guest's download. The API key itself is
# never handed to the guest; this token expires in about an hour.
data "http" "iam_token" {
  url    = "https://iam.cloud.ibm.com/identity/token"
  method = "POST"

  request_headers = {
    "Content-Type" = "application/x-www-form-urlencoded"
    "Accept"       = "application/json"
  }

  request_body = "grant_type=urn%3Aibm%3Aparams%3Aoauth%3Agrant-type%3Aapikey&apikey=${urlencode(var.ibmcloud_api_key)}"
}

# The security group is a /32 allowlist, so a changed ISP address silently
# black-holes SSH and the UI. Resolve the current one at plan time instead of
# pinning a literal that goes stale.
data "http" "my_ip" {
  count              = var.detect_my_ip ? 1 : 0
  url                = var.ip_lookup_url
  request_timeout_ms = 10000
}
