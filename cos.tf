# Private bucket holding the GKLM installer archive. The guest pulls from here
# in-region instead of taking a multi-gigabyte upload over the SSH provisioner,
# which is slow from a laptop and does not resume when the connection drops.
#
# This is a data source, not a resource, for the same reason the resource group
# and the SSH keys are: `terraform destroy` tears the GKLM server down
# routinely, and it must never take the installer archive with it. Create the
# bucket once; see "Staging the installer archive" in README.md.
data "ibm_cos_bucket" "installers" {
  bucket_name          = var.installer_cos_bucket
  resource_instance_id = data.ibm_resource_instance.cos.id
  bucket_region        = var.region
  bucket_type          = "region_location"
}
