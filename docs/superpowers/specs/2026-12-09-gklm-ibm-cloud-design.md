# GKLM 5.1 on a new IBM Cloud VPC

## Intent

Stand up one IBM Guardium Key Lifecycle Manager 5.1 server on IBM Cloud from the local installer archive `gklm_v51_linux_1.tar.gz`, and give it a DNS name that contains both `ocs-qe` and `gklm`. The server is a traditional Linux install (WebSphere Liberty, bundled Db2, GKLM), reachable for the UI and for KMIP.

## Goals

- Terraform in this `gklm` folder creates a new VPC and one RHEL virtual server, then silently installs GKLM 5.1 as root.
- The public name is `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com`.
- After apply, the UI answers on `https://gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com:9443` and KMIP answers on port 5696.
- Admin and Db2 passwords are supplied at apply time and are not written into git.
- `terraform destroy` removes only the GKLM stack this configuration creates. Existing ODF QE resources stay.

## Non-goals

- A second GKLM node, multi-master replication, or a clone.
- Fix packs on top of the 5.1 archive.
- Registering an OpenShift / ODF cluster as a KMIP client, creating device certificates, or editing `csi-kms-connection-details`.
- VPC peering to `odf-qe-vpc`.
- Buying or delegating a brand-new registered domain. The name is a DNS record in the zone this account already serves.

## Anti-goals

- Publishing the UI or KMIP port to the whole internet.
- Committing the IBM Cloud API key, the GKLM password, the Db2 password, or the 4.7 GB installer.
- Installing onto a network filesystem, or onto an image that was already hardened.
- A destroy that deletes the `odf-qe` resource group, `odf-qe-vpc`, the CIS instance `odf-qe-cis`, the zone `ibmcloud2.qe.rh-ocs.com`, existing DNS records, SSH keys, or any other pre-existing ODF QE resource.

## Constraints

- Installer: `/Users/paragkamble/Downloads/gklm_v51_linux_1.tar.gz` (about 4.7 GB). Install from a local disk on the server. IBM documents that a network mount is unsupported, that the install can take more than an hour, and that Db2 may require one reboot followed by a second run of the installer.
- Silent install is root-only. SELinux off, umask `022`, bash installed, `/`, `/opt`, `/home`, and `/tmp` not mounted `noexec` or `nosuid`.
- Linux packages required before Db2 setup: `libaio` (provides `libaio.so.1`) and `compat-libstdc++` (provides `libstdc++.so.6`).
- User ids in the response file are limited to letters, digits, and underscore.
- GKLM 5.1 traditional on x86-64 supports RHEL 9.4 and 9.6 (support-matrix footnote for the 5.1 column: RHEL 9.4 onwards). RHEL 8 is not listed for 5.1.
- License: `silent_install.sh <response> -acceptLicense` accepts IBM's license terms. Running apply is that acceptance.
- The sample response file `SKLM_Silent_Linux_Resp.xml` lives in the archive. Its element names are the source of truth. This design does not invent XML keys.

## Approaches

1. **Virtual server in the existing `odf-qe-vpc`.** Private KMIP to clusters already on that VPC. Rejected. The server would share fate and firewall surface with the QE clusters.
2. **New VPC, chosen.** Terraform creates the network and the server. The DNS name is how an operator or a later cluster finds it. Nothing in `odf-qe-vpc` is modified. A destroy removes only this stack. Existing ODF QE objects are read with data sources and are never Terraform-managed resources.
3. **Machine only, install by hand.** Dropped. The request is to set up and configure GKLM, which includes the silent install.

DNS, settled here as the builder's call: an A record in the existing CIS zone `ibmcloud2.qe.rh-ocs.com` on CIS instance `odf-qe-cis`. The record name `gklm.ocs-qe` yields `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com`. A registrar purchase is out of scope, and this zone is already the one IBM Cloud clusters in this account use (`base_domain: ibmcloud2.qe.rh-ocs.com`).

## What was decided

- One server, new VPC, region `us-south`, zone `us-south-2` (same region as the existing ODF IBM Cloud configs, so a later peering is possible). This region and zone are a builder call.
- Resource group: existing `odf-qe` (data source only). VPC and names are new. Builder call, so apply does not need permission to create resource groups. Decided by the operator: destroy must not delete existing ODF QE resources.
- Names use the prefix `ocs-qe-gklm`: VPC `ocs-qe-gklm-vpc`, subnet `ocs-qe-gklm-subnet`, security group `ocs-qe-gklm-sg`, instance `ocs-qe-gklm`.
- Address prefixes are automatic. The subnet has 256 IPv4 addresses in `us-south-2`.
- A public gateway on the subnet provides outbound access for `dnf`. A floating IP is attached so SSH, the DNS A record, the UI, and KMIP work from outside the VPC.
- Image default: `ibm-redhat-9-6-minimal-amd64-1` (stock IBM Cloud RHEL 9.6, same name the Ceph VSI Terraform already uses). Overridable. It is a catalog image, not a hardened custom image.
- Profile default: `bx2-4x16` (4 vCPU, 16 GB RAM). Boot volume 100 GB, one filesystem, so `/opt`, `/home`, and `/tmp` sit on local root disk with room past IBM's minimums (16 GB free on `/` and `/opt`, 7 GB in `/home`, 4 GB in `/tmp`).
- SSH keys: existing keys `ocs4-jenkins` and `openshift-dev`, both overridable.
- Security group inbound, all from a required `allowed_cidrs` list with no default: TCP 22, TCP 9443, TCP 5696. Egress is open so package install works. Ports 1441, 3801, 9080, and 50100 stay closed.
- Hostname on the server is the FQDN above, set before the installer runs.
- GKLM admin user default `sklmadmin`. Db2 admin user default `sklmdb51`. Passwords are required sensitive variables.
- IBM Cloud API key is a required sensitive variable. Prefer `TF_VAR_ibmcloud_api_key`.

## Runtime shape

```
laptop (terraform apply, holds the tar and the API key)
    |  SSH to floating IP, copies the tar, runs silent install
    v
IBM Cloud resource group odf-qe
    VPC ocs-qe-gklm-vpc
      subnet ocs-qe-gklm-subnet (us-south-2, public gateway)
        VSI ocs-qe-gklm   RHEL 9.6, 100 GB boot
          GKLM UI   :9443
          KMIP      :5696
CIS odf-qe-cis
  zone ibmcloud2.qe.rh-ocs.com
    A  gklm.ocs-qe  -> floating IP
```

Apply order:

1. Create the VPC, subnet, public gateway, security group, instance, floating IP, and DNS record.
2. Cloud-init sets the hostname, disables SELinux, sets umask `022`, and installs `bash`, `libaio`, and `compat-libstdc++`.
3. From the machine running Terraform, copy the tar to `/opt/gklm-install` on the server and extract it there.
4. Encrypt the two passwords with the Installation Manager `imcl` that ships inside the archive.
5. Write the response file from `SKLM_Silent_Linux_Resp.xml`: repository locations point at the extracted tree, admin and Db2 users and encrypted passwords are filled, fresh install (no migration).
6. Run `./silent_install.sh <response> -acceptLicense` as root.
7. If the installer asks for the Db2 reboot, reboot, wait for SSH, and run the installer again.
8. Apply finishes when TCP 9443 accepts connections. The log paths IBM documents are `/var/ibm/InstallationManager/logs/native` and `/var/ibm/InstallationManager/logs/sklmLogs`.

Terraform state will contain the API key and the passwords because they are inputs to the install. State stays local and is not committed.

Outputs: FQDN, floating IP, private IP, UI URL, KMIP `host:5696`.

## Destroy

`terraform destroy` deletes only objects this state created. Existing ODF QE objects are data sources, so they are not in state and IBM Cloud is not asked to delete them.

Read only, never created or destroyed:

- Resource group `odf-qe`
- VPC `odf-qe-vpc` and its subnets, security groups, and instances
- CIS instance `odf-qe-cis`
- DNS zone `ibmcloud2.qe.rh-ocs.com` and every DNS record that already exists in it
- SSH keys `ocs4-jenkins` and `openshift-dev`
- The RHEL image

Created by this stack, and removed on destroy:

- VPC `ocs-qe-gklm-vpc`, its subnet, public gateway, security group, virtual server, and floating IP
- The single new A record `gklm.ocs-qe` in the existing zone

No `resource "ibm_resource_group"`, `resource "ibm_cis"`, `resource "ibm_cis_domain"`, or `resource "ibm_is_vpc"` whose name is an existing ODF QE VPC. No `terraform import` of existing ODF QE objects. Sharing the `odf-qe` resource group does not put the rest of that group under this state. IBM Cloud deletes a VPC only when that VPC itself is deleted.

## Left to the builder

- The exact response-file keys and the `imcl encryptString` invocation, taken from the archive rather than from this document.
- The RHEL 9 package name that provides `libstdc++.so.6` if it is not `compat-libstdc++`.
- How the installer signals "reboot and rerun", taken from the install log on first use.
- File split under this folder (`versions.tf`, `variables.tf`, `main.tf`, install script template, `outputs.tf`, `terraform.tfvars.example`). The example tfvars contains no secrets.
- Timeouts long enough for a multi-hour install and one reboot.

The archive could not be read from this environment (macOS denied `~/Downloads`). Implementation starts by listing it on the operator machine. The archive itself is not copied into git. Only a response-file template with placeholders is.
