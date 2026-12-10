# IBM Guardium Key Lifecycle Manager on IBM Cloud

Terraform creates one GKLM 5.1 server in a new VPC and installs it from a local archive. The server’s public name is `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com`.

| | |
|---|---|
| UI | `https://gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com:9443` |
| KMIP | `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com:5696` |
| SSH | port 22, user `root`, using `ssh_private_key_path` |
| Region / zone | `us-south` / `us-south-2` |

`terraform apply` runs IBM’s silent installer with `-acceptLicense`. That accepts the GKLM license.

The install copies about 4.7 GB to the guest, reboots once so SELinux is off, and can run for more than an hour. Leave the session running until apply finishes.

## What must already exist

These objects are read only. This configuration does not create or delete them.

| Object | Default name |
|---|---|
| Resource group | `odf-qe` |
| CIS instance | `odf-qe-cis` |
| DNS zone | `ibmcloud2.qe.rh-ocs.com` |
| SSH keys | `ocs4-jenkins` and `openshift-dev` |
| Image | `ibm-redhat-9-6-minimal-amd64-1` |

`ssh_private_key_path` must be the private key for one of those two SSH keys. Terraform connects as `root` to copy the archive and run the installer.

The machine running Terraform must be inside `allowed_cidrs`. That list is the only source allowed to reach ports 22, 9443, and 5696.

## What this creates

| Name | Resource |
|---|---|
| `ocs-qe-gklm-vpc` | VPC with automatic address prefixes |
| `ocs-qe-gklm-pgw` | Public gateway |
| `ocs-qe-gklm-subnet` | Subnet, 256 addresses |
| `ocs-qe-gklm-sg` | Security group |
| `ocs-qe-gklm` | RHEL 9.6 VSI, profile `bx2-4x16`, 100 GB boot volume |
| `ocs-qe-gklm-fip` | Floating IP |
| `gklm.ocs-qe` | CIS A record, TTL 300 seconds, proxy off |

Inbound TCP is limited to ports 22, 9443, and 5696 from `allowed_cidrs`. Other GKLM ports, including 1441, 3801, 9080, and 50100, stay closed. Outbound traffic is open.

There is no VPC peering to `odf-qe-vpc`. This is a single server, not a multi-master cluster.

## Requirements

- Terraform `>= 1.5.0`
- IBM Cloud provider `IBM-Cloud/ibm` `>= 1.70.0, < 2.0.0`
- `hashicorp/null` `~> 3.2`
- An IBM Cloud API key that can create VPC resources in the resource group and one DNS record on the existing CIS instance
- The GKLM 5.1 Linux archive on the machine that runs Terraform
- `bash` and `ssh` on that machine

## Variables

Copy the example and edit it. `terraform.tfvars` is gitignored.

```bash
cp terraform.tfvars.example terraform.tfvars
```

### Required

| Variable | Description |
|---|---|
| `ibmcloud_api_key` | IBM Cloud API key. Sensitive. Stored in local Terraform state. |
| `ssh_private_key_path` | Path to the private key that matches `ocs4-jenkins` or `openshift-dev`. |
| `allowed_cidrs` | CIDRs allowed to reach ports 22, 9443, and 5696. At least one entry. `0.0.0.0/0` and `::/0` are rejected. |
| `sklm_admin_password` | GKLM UI admin password. Sensitive. See the password rules below. |
| `db2_admin_password` | Db2 administrator password. Sensitive. Same rules. |

`CHANGE_ME` in the example does not pass these rules. Replace it before `terraform plan`.

Password rules enforced by Terraform:

- 8 to 20 characters
- at least 3 letters and 2 digits
- no spaces
- at least one character from this set:

  ```text
  ~@_/+:`!#$%^&*()=}{][|"';?.<,>-
  ```
- no ascending run of 3 letters or digits (`abc`, `123`)

A value that passes plan can still be rejected later if it repeats one character three times (`aaa`, `111`). GKLM’s own policy describes that repeat limit. This check does not rotate a password after GKLM is already installed. A later apply with a different password stops with an already-installed error and leaves the original passwords in place.

Example that passes the Terraform check: `Qkzmw12!`

### Optional

| Variable | Default | Description |
|---|---|---|
| `region` | `us-south` | IBM Cloud region. |
| `zone` | `us-south-2` | Zone for the gateway, subnet, and VSI. |
| `resource_group_name` | `odf-qe` | Existing resource group. |
| `cis_instance_name` | `odf-qe-cis` | Existing CIS instance. |
| `dns_zone` | `ibmcloud2.qe.rh-ocs.com` | Existing CIS zone. |
| `dns_record_name` | `gklm.ocs-qe` | A-record label. The FQDN is this label plus `dns_zone`. |
| `ssh_key_name` | `ocs4-jenkins` | Existing VPC SSH key attached to the VSI. |
| `shared_ssh_key_name` | `openshift-dev` | Second existing VPC SSH key attached to the VSI. |
| `image_name` | `ibm-redhat-9-6-minimal-amd64-1` | Existing VPC image. |
| `instance_profile` | `bx2-4x16` | VSI profile. |
| `installer_tar` | `/Users/paragkamble/Downloads/gklm_v51_linux_1.tar.gz` | Local path to `gklm_v51_linux_1.tar.gz`. |
| `sklm_admin_user` | `sklmadmin` | GKLM admin user. Letters, digits, and underscores only. |
| `db2_admin_user` | `sklmdb51` | Db2 user and instance name. At most 8 characters. Letters, digits, and underscores only. |

Point `installer_tar` at the archive in this repo when that is the copy you use:

```hcl
installer_tar = "/Users/paragkamble/Documents/ODF/gklm/bin/gklm_v51_linux_1.tar.gz"
```

The archive matches `bin/*.tar.gz` and is not committed.

Minimal `terraform.tfvars`:

```hcl
ibmcloud_api_key     = "your-api-key"
ssh_private_key_path = "/path/to/ocs4-jenkins"
sklm_admin_password  = "Qkzmw12!"
db2_admin_password   = "Qkzmw12!"
allowed_cidrs        = ["203.0.113.10/32"]
installer_tar        = "/Users/paragkamble/Documents/ODF/gklm/bin/gklm_v51_linux_1.tar.gz"
```

Use your own public address in `allowed_cidrs`. `203.0.113.10/32` is a documentation address.

## Deploy

From this directory:

```bash
terraform init
terraform plan
terraform apply
```

`terraform plan` shows the VPC, server, floating IP, and DNS record. The silent install runs during apply, after the guest reboots with SELinux disabled.

When apply completes:

```bash
terraform output
```

| Output | Meaning |
|---|---|
| `fqdn` | Public DNS name |
| `floating_ip` | Public address |
| `private_ip` | Address on `ocs-qe-gklm-subnet` |
| `ui_url` | `https://<fqdn>:9443` |
| `kmip_endpoint` | `<fqdn>:5696` |

Sign in to the UI as `sklmadmin` (or `sklm_admin_user`) with `sklm_admin_password`.

State is local. `terraform.tfstate` contains the API key and both passwords. It is gitignored. Do not commit `terraform.tfvars`, the archive, or `*.tfstate`.

A second apply with the same server and the same passwords does not install GKLM again. Replacing the VSI runs the install on the new guest.

## Destroy

```bash
terraform plan -destroy
terraform destroy
```

Destroy removes only what this state created:

- VPC `ocs-qe-gklm-vpc`, its public gateway, subnet, and security group
- VSI `ocs-qe-gklm`, its boot volume, and floating IP `ocs-qe-gklm-fip`
- the single CIS A record `gklm.ocs-qe` in `ibmcloud2.qe.rh-ocs.com`

The resource group `odf-qe`, CIS instance `odf-qe-cis`, the zone, every other DNS record, both SSH keys, the RHEL image, and `odf-qe-vpc` stay in place. Sharing the `odf-qe` resource group does not put the rest of that group into this state.

Destroy deletes the cloud server. It does not run a GKLM uninstall on a machine you intend to keep. After destroy, the UI and KMIP endpoint stop resolving to this server.

## Files that stay out of git

| Path | Why |
|---|---|
| `terraform.tfvars` | API key, passwords, and your CIDRs |
| `*.tfstate` | Same secrets, plus resource ids |
| `bin/*.tar.gz` | GKLM installer archive |
| `templates/SKLM_Silent_Linux_Resp.xml` | Sample response file extracted from the archive |
| `.terraform/` | Provider plugins |
