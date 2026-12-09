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
    condition     = can(regex("^[A-Za-z0-9_]+$", var.db2_admin_user))
    error_message = "db2_admin_user may contain only letters, digits, and underscores."
  }
}

variable "sklm_admin_password" {
  type      = string
  sensitive = true
}

variable "db2_admin_password" {
  type      = string
  sensitive = true
}
