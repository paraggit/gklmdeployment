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

variable "cis_instance_name" {
  type    = string
  default = "odf-qe-cis"
}

variable "dns_zone" {
  type    = string
  default = "ibmcloud2.qe.rh-ocs.com"
}

variable "dns_record_name" {
  type    = string
  default = "gklm.ocs-qe"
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

variable "allowed_cidrs" {
  type = list(string)

  validation {
    condition     = length(var.allowed_cidrs) > 0 && !contains(var.allowed_cidrs, "0.0.0.0/0") && !contains(var.allowed_cidrs, "::/0")
    error_message = "Provide at least one CIDR and exclude the open internet."
  }
}

variable "installer_tar" {
  type    = string
  default = "/Users/paragkamble/Downloads/gklm_v51_linux_1.tar.gz"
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
      length(regexall("[~@_/+:`!#$%^&*()=}{\\]\\[\\\\|\"';?.<,>-]", var.db2_admin_password)) >= 1 &&
      length(regexall("abc|bcd|cde|def|efg|fgh|ghi|hij|ijk|jkl|klm|mno|nop|opq|pqr|qrs|rst|stu|tuv|uvw|vwx|wxy|xyz|012|123|234|345|456|567|678|789", lower(var.db2_admin_password))) == 0
    )
    error_message = "db2_admin_password must be 8 through 20 characters, with at least 3 letters, at least 2 digits, no spaces, at least one character from ~@_/+:`!#$%^&*()=}{][\\|\"';?.<,>- , and no more than 2 sequential characters (abc, 123)."
  }
}
