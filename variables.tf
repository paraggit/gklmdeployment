variable "ibmcloud_api_key" {
  type      = string
  sensitive = true
}

variable "region" {
  type    = string
  default = "us-south"
}

variable "zone" {
  type    = string
  default = "us-south-2"
}

variable "resource_group_name" {
  type    = string
  default = "odf-qe"
}

variable "ssh_key_name" {
  type    = string
  default = "ocs4-jenkins"
}

variable "shared_ssh_key_name" {
  type    = string
  default = "openshift-dev"
}

variable "ssh_private_key_path" {
  type = string
}

variable "image_name" {
  type    = string
  default = "ibm-redhat-9-6-minimal-amd64-1"
}

variable "instance_profile" {
  type    = string
  default = "bx2-4x16"
}

# Extra sources beyond the address detect_my_ip finds. Leave empty for the
# common case: the machine running Terraform reaches the guest on its own
# current public address, which an ISP may change between applies.
variable "allowed_cidrs" {
  type    = list(string)
  default = []

  validation {
    condition     = !contains(var.allowed_cidrs, "0.0.0.0/0") && !contains(var.allowed_cidrs, "::/0")
    error_message = "Exclude the open internet from allowed_cidrs."
  }
}

# Sources allowed to reach KMIP on 5696 and nothing else. A key client is not
# an administrator: it has no reason to reach SSH or the admin UI, so these
# stay out of allowed_cidrs. An OpenShift cluster leaves through its public
# gateway NAT address, one per zone, and a CSI pod can land in any of them, so
# list every zone or encryption works only where scheduling happens to put it.
variable "kmip_client_cidrs" {
  type    = list(string)
  default = []

  validation {
    condition     = !contains(var.kmip_client_cidrs, "0.0.0.0/0") && !contains(var.kmip_client_cidrs, "::/0")
    error_message = "Exclude the open internet from kmip_client_cidrs."
  }
}

# Ports served to the whole internet, for access that does not depend on the
# operator's current address. Empty by default, and deliberately not reachable
# through allowed_cidrs, which still rejects 0.0.0.0/0: exposing a key server
# should be a named decision that shows up in a diff, not a CIDR someone pasted
# into a list.
#
# Opening 9443 puts the GKLM login page in front of the internet, and GKLM
# locks an account after 3 failed attempts (tklm.lockout.attempts), so anyone
# can lock the admin out. Opening 5696 publishes the key serving port, though
# KMIP there demands a client certificate. Opening 22 is the widest: sshd takes
# keys only, but it need not be public for terraform, because detect_my_ip
# re-adds the current address at every plan. Opening admin_proxy_port exposes
# the same endpoint as 9443, so it carries the same lockout risk.
variable "public_ports" {
  type    = list(number)
  default = []

  validation {
    condition     = length(setsubtract(toset(var.public_ports), toset([22, 443, 6443, 9443, 5696]))) == 0
    error_message = "public_ports may contain only 22, 443, 6443, 9443, or 5696. Other GKLM ports stay closed."
  }
}

# GKLM serves its admin REST API on 9443, but the Jenkins runners that drive
# ocs-ci have no direct egress: every request leaves through
# squid.corp.redhat.com:3128, and that proxy answers CONNECT for a fixed port
# list. 443 and 6443 are on it; 9443 and 5696 are not. A deploy pointed at
# 9443 therefore dies with "403 Forbidden" from squid before a packet reaches
# this host, and bypassing the proxy instead just times out.
#
# systemd-socket-proxyd republishes the Liberty endpoint on this port so those
# runners have a way in. Set GKLM_ADMIN_PORT in ocs-ci to match.
#
# 0 disables the forwarder, for a lab whose clients reach 9443 directly.
variable "admin_proxy_port" {
  type    = number
  default = 443

  validation {
    condition     = contains([0, 443, 6443], var.admin_proxy_port)
    error_message = "admin_proxy_port must be 443 or 6443, the ports squid.corp.redhat.com will CONNECT to, or 0 to disable the forwarder."
  }
}

variable "detect_my_ip" {
  type    = bool
  default = true
}

# Returns this machine's public IPv4 as a bare address in the body.
variable "ip_lookup_url" {
  type    = string
  default = "https://api.ipify.org"

  validation {
    condition     = can(regex("^https://", var.ip_lookup_url))
    error_message = "ip_lookup_url must be https so the answer cannot be rewritten in transit."
  }
}

variable "cos_instance_name" {
  type    = string
  default = "ODF-QE-IBM-COS"
}

variable "installer_cos_bucket" {
  type    = string
  default = "odf-qe-gklm-installers"
}

variable "installer_cos_object" {
  type    = string
  default = "gklm_v51_linux_1.tar.gz"
}

# s3.direct keeps the pull on IBM's network: in-region, and no public egress.
variable "installer_cos_endpoint" {
  type    = string
  default = "s3.direct.us-south.cloud-object-storage.appdomain.cloud"
}

# The guest verifies the download against this before unpacking. A truncated
# transfer must fail loudly rather than become a broken install.
variable "installer_sha256" {
  type = string

  validation {
    condition     = can(regex("^[a-f0-9]{64}$", lower(var.installer_sha256)))
    error_message = "installer_sha256 must be a 64 character hex SHA-256 digest."
  }
}

variable "sklm_admin_user" {
  type    = string
  default = "sklmadmin"

  validation {
    condition     = can(regex("^[A-Za-z0-9_]+$", var.sklm_admin_user))
    error_message = "sklm_admin_user may contain only letters, digits, and underscores."
  }
}

variable "db2_admin_user" {
  type    = string
  default = "sklmdb51"

  validation {
    condition     = length(var.db2_admin_user) <= 8 && can(regex("^[A-Za-z0-9_]+$", var.db2_admin_user))
    error_message = "db2_admin_user must be at most 8 characters and may contain only letters, digits, and underscores."
  }
}

variable "sklm_admin_password" {
  type      = string
  sensitive = true

  validation {
    condition = (
      length(var.sklm_admin_password) >= 8 &&
      length(var.sklm_admin_password) <= 20 &&
      length(regexall("[A-Za-z]", var.sklm_admin_password)) >= 3 &&
      length(regexall("[0-9]", var.sklm_admin_password)) >= 2 &&
      length(regexall("[[:space:]]", var.sklm_admin_password)) == 0 &&
      length(regexall("[~@_/+:`!#$%^&*()=}{\\]\\[\\\\|\"';?.<,>-]", var.sklm_admin_password)) >= 1 &&
      length(regexall("abc|bcd|cde|def|efg|fgh|ghi|hij|ijk|jkl|klm|mno|nop|opq|pqr|qrs|rst|stu|tuv|uvw|vwx|wxy|xyz|012|123|234|345|456|567|678|789", lower(var.sklm_admin_password))) == 0
    )
    error_message = "sklm_admin_password must be 8 through 20 characters, with at least 3 letters, at least 2 digits, no spaces, at least one character from ~@_/+:`!#$%^&*()=}{][\\|\"';?.<,>- , and no more than 2 sequential characters (abc, 123)."
  }
}

# Db2 accepts a much narrower character set than GKLM does. The installer
# fails late, after both prerequisite checks pass, with:
#   CTGKM9116E - Invalid Db2 password. Db2 password must contain only
#   alphanumeric or any of the following special characters @ ~ + _ : /
# Reject those characters here rather than an hour into an apply.
variable "db2_admin_password" {
  type      = string
  sensitive = true

  validation {
    condition = (
      length(var.db2_admin_password) >= 8 &&
      length(var.db2_admin_password) <= 20 &&
      length(regexall("[A-Za-z]", var.db2_admin_password)) >= 3 &&
      length(regexall("[0-9]", var.db2_admin_password)) >= 2 &&
      length(regexall("[[:space:]]", var.db2_admin_password)) == 0 &&
      can(regex("^[A-Za-z0-9@~+_:/]+$", var.db2_admin_password)) &&
      length(regexall("[@~+_:/]", var.db2_admin_password)) >= 1 &&
      length(regexall("abc|bcd|cde|def|efg|fgh|ghi|hij|ijk|jkl|klm|mno|nop|opq|pqr|qrs|rst|stu|tuv|uvw|vwx|wxy|xyz|012|123|234|345|456|567|678|789", lower(var.db2_admin_password))) == 0
    )
    error_message = "db2_admin_password must be 8 through 20 characters, using only letters, digits, and @ ~ + _ : / , with at least 3 letters, at least 2 digits, no spaces, at least one of @ ~ + _ : / , and no more than 2 sequential characters (abc, 123)."
  }
}
