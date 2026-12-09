# GKLM 5.1 IBM Cloud Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Terraform creates a new IBM Cloud VPC and one RHEL 9.6 virtual server, silently installs Guardium Key Lifecycle Manager 5.1 from the local tar, and publishes `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com`.

**Architecture:** Existing ODF QE objects are data sources only, so they never enter Terraform state. This stack creates VPC `ocs-qe-gklm-vpc`, one server, a floating IP, and one DNS A record in the existing CIS zone. A null resource copies the installer to the server's local disk and runs IBM's silent install.

**Tech Stack:** Terraform 1.15, provider `IBM-Cloud/ibm` `>= 1.70.0, < 2.0.0`, provider `hashicorp/null` `~> 3.2`, cloud-init, Python 3 unittest.

**Spec:** `docs/superpowers/specs/2026-12-09-gklm-ibm-cloud-design.md`

## Global Constraints

- Public name is `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com`. UI `https://gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com:9443`. KMIP port `5696`.
- New VPC in existing resource group `odf-qe`. Region `us-south`, zone `us-south-2`. Prefix `ocs-qe-gklm`.
- `terraform destroy` removes only this stack. Resource group `odf-qe`, VPC `odf-qe-vpc`, CIS instance `odf-qe-cis`, zone `ibmcloud2.qe.rh-ocs.com`, pre-existing DNS records, and SSH keys `ocs4-jenkins` and `openshift-dev` are data sources, never resources. No `terraform import` of those objects.
- Image default `ibm-redhat-9-6-minimal-amd64-1`. Profile default `bx2-4x16`. Boot volume `100` GB. Subnet `256` IPv4 addresses. Address prefix management `auto`.
- Inbound TCP `22`, `9443`, `5696` from required `allowed_cidrs` only. Egress open. Ports `1441`, `3801`, `9080`, and `50100` stay closed.
- Installer path default `/Users/paragkamble/Downloads/gklm_v51_linux_1.tar.gz`, copied to `/opt/gklm-install` on the server. Root silent install. `silent_install.sh <response> -acceptLicense`.
- SELinux off, umask `022`, bash installed, `libaio` and `compat-libstdc++` (or the package that provides `libstdc++.so.6`).
- Admin user default `sklmadmin`. Db2 user default `sklmdb51`. User ids match `^[A-Za-z0-9_]+$`. Passwords and the API key are sensitive, required, and absent from git and from `user_data`.
- DNS A record name `gklm.ocs-qe` on CIS `odf-qe-cis`, zone `ibmcloud2.qe.rh-ocs.com`, `proxied = false`, `ttl = 300`.
- Do not run `terraform apply` or `terraform destroy` as a verification step. Do not `git init`. Commit steps run only when `git rev-parse` already succeeds in this directory.

## Review Focus

- A later edit declares the `odf-qe` resource group, `odf-qe-vpc`, the CIS instance, or the DNS zone as a `resource`, and destroy deletes live ODF QE infrastructure. Expected: those names exist only as data-source arguments.
- `allowed_cidrs` contains `0.0.0.0/0` or `::/0`, and the UI and KMIP ports are reachable from the internet. Expected: variable validation rejects the plan.
- GKLM or Db2 passwords are interpolated into cloud-init `user_data`, which IBM Cloud shows on the instance. Expected: passwords are process environment on the SSH provisioner only.
- The DNS label or zone default drifts, and the published name is not `gklm.ocs-qe.ibmcloud2.qe.rh-ocs.com`. Expected: `local.fqdn`, the A record, and `ui_url` use those two defaults.
- The silent install runs without `-acceptLicense`, or from a directory other than `/opt/gklm-install`. Expected: the install script passes `-acceptLicense` and extracts only under `/opt/gklm-install`.

---

## File map

- `versions.tf` — Terraform and provider constraints, provider block.
- `variables.tf` — inputs and validation.
- `data.tf` — existing ODF QE lookups only.
- `locals.tf` — `local.fqdn`, `local.gklm_ingress`.
- `network.tf` — VPC, public gateway, subnet, security group, rules.
- `compute.tf` — instance and floating IP.
- `dns.tf` — one A record.
- `outputs.tf` — FQDN, addresses, UI URL, KMIP endpoint.
- `install.tf` — copy the tar and run the silent install.
- `templates/cloud-init.yaml.tftpl` — hostname, SELinux, umask, packages. Template variable: `fqdn` only.
- `templates/install-gklm.sh.tftpl` — extract, encrypt, install. No password template variables.
- `terraform.tfvars.example` — placeholders, no secrets.
- `.gitignore` — state, `.terraform/`, real `*.tfvars`.
- `tests/test_existing_objects.py` — destroy boundary and variable validation.
- `tests/test_network.py` — names, ports, ingress CIDR source.
- `tests/test_compute_dns.py` — instance, floating IP, FQDN.
- `tests/test_install.py` — license flag, local install dir, secrets out of user_data.

Helper used by every test file, defined in each file so tasks stay independent:

```python
def tf_sources():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    parts = []
    for pattern in ("*.tf", "templates/*.tftpl", "terraform.tfvars.example"):
        for path in sorted(root.glob(pattern)):
            parts.append(path.read_text())
    return "\n".join(parts)
```

### Task 1: Inputs and existing-object lookups

**Files:**
- Create: `versions.tf`
- Create: `variables.tf`
- Create: `data.tf`
- Create: `locals.tf`
- Create: `terraform.tfvars.example`
- Create: `.gitignore`
- Test: `tests/test_existing_objects.py`

**Interfaces:**
- Consumes: nothing
- Produces: `var.ibmcloud_api_key` (string, sensitive, required), `var.region` (default `"us-south"`), `var.zone` (default `"us-south-2"`), `var.resource_group_name` (default `"odf-qe"`), `var.cis_instance_name` (default `"odf-qe-cis"`), `var.dns_zone` (default `"ibmcloud2.qe.rh-ocs.com"`), `var.dns_record_name` (default `"gklm.ocs-qe"`), `var.ssh_key_name` (default `"ocs4-jenkins"`), `var.shared_ssh_key_name` (default `"openshift-dev"`), `var.ssh_private_key_path` (string, required), `var.image_name` (default `"ibm-redhat-9-6-minimal-amd64-1"`), `var.instance_profile` (default `"bx2-4x16"`), `var.allowed_cidrs` (list of string, required, no default), `var.installer_tar` (default `"/Users/paragkamble/Downloads/gklm_v51_linux_1.tar.gz"`), `var.sklm_admin_user` (default `"sklmadmin"`), `var.db2_admin_user` (default `"sklmdb51"`), `var.sklm_admin_password` (string, sensitive, required), `var.db2_admin_password` (string, sensitive, required). Data sources `data.ibm_resource_group.odf_qe`, `data.ibm_cis.odf_qe`, `data.ibm_cis_domain.zone`, `data.ibm_is_ssh_key.primary`, `data.ibm_is_ssh_key.shared`, `data.ibm_is_image.rhel`. `local.fqdn = "${var.dns_record_name}.${var.dns_zone}"`.

- [ ] **Step 1: Write the failing test**

```python
import re
import unittest
from pathlib import Path

def collapsed_sources():
    root = Path(__file__).resolve().parents[1]
    parts = []
    for pattern in ("*.tf", "templates/*.tftpl", "terraform.tfvars.example"):
        for path in sorted(root.glob(pattern)):
            parts.append(path.read_text())
    return re.sub(r"\s+", " ", "\n".join(parts))

class ExistingObjectsTest(unittest.TestCase):
    def test_odf_qe_objects_are_not_managed_resources(self):
        text = collapsed_sources()
        for forbidden in (
            'resource "ibm_resource_group"',
            'resource "ibm_cis"',
            'resource "ibm_cis_domain"',
            'resource "ibm_is_ssh_key"',
            'resource "ibm_is_image"',
            "ibm_is_vpc_peering",
            "odf-qe-vpc",
            "odf-qe-sg",
            "sn-20250917-02",
            "terraform import",
            'backend "',
        ):
            self.assertNotIn(forbidden, text)
        for required in (
            'data "ibm_resource_group" "odf_qe"',
            "name = var.resource_group_name",
            'data "ibm_cis" "odf_qe"',
            "name = var.cis_instance_name",
            'data "ibm_cis_domain" "zone"',
            "domain = var.dns_zone",
            'default = "odf-qe"',
            'default = "odf-qe-cis"',
            'default = "ibmcloud2.qe.rh-ocs.com"',
            'default = "gklm.ocs-qe"',
            'default = "ocs4-jenkins"',
            'default = "openshift-dev"',
            'default = "ibm-redhat-9-6-minimal-amd64-1"',
            'default = "bx2-4x16"',
            'default = "/Users/paragkamble/Downloads/gklm_v51_linux_1.tar.gz"',
            'fqdn = "${var.dns_record_name}.${var.dns_zone}"',
        ):
            self.assertIn(required, text)

    def test_allowed_cidrs_reject_the_open_internet(self):
        raw = "\n".join(
            path.read_text()
            for path in sorted(Path(__file__).resolve().parents[1].glob("*.tf"))
        )
        block = raw.split('variable "allowed_cidrs"', 1)[1].split("\nvariable ", 1)[0]
        self.assertNotRegex(block, r"default\s*=")
        self.assertIn("0.0.0.0/0", block)
        self.assertIn("::/0", block)
        self.assertIn("length(var.allowed_cidrs) > 0", block)

    def test_user_ids_example_and_gitignore(self):
        root = Path(__file__).resolve().parents[1]
        text = collapsed_sources()
        self.assertIn("^[A-Za-z0-9_]+$", text)
        self.assertIn('default = "sklmadmin"', text)
        self.assertIn('default = "sklmdb51"', text)
        example = (root / "terraform.tfvars.example").read_text()
        self.assertIn("CHANGE_ME", example)
        self.assertIn("203.0.113.10/32", example)
        self.assertNotIn("0.0.0.0/0", example)
        gitignore = (root / ".gitignore").read_text()
        self.assertIn("*.tfvars", gitignore)
        self.assertIn(".terraform/", gitignore)
        self.assertIn("*.tfstate", gitignore)
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `python3 -m unittest tests/test_existing_objects.py -v`

Expected: FAIL because `versions.tf` / `variables.tf` are absent or the assertions do not hold.

- [ ] **Step 3: Add the scaffold**

`versions.tf`: `required_version = ">= 1.5.0"`. Provider `ibm` source `IBM-Cloud/ibm` version `>= 1.70.0, < 2.0.0`. Provider `null` source `hashicorp/null` version `~> 3.2`. Provider `ibm` sets `ibmcloud_api_key = var.ibmcloud_api_key` and `region = var.region`.

`variables.tf`: the variables in this task's Interfaces, with those defaults. Declare `variable "allowed_cidrs"` before another `variable` block so the test can slice it. It has no `default`. Its validation `condition` is `length(var.allowed_cidrs) > 0 && !contains(var.allowed_cidrs, "0.0.0.0/0") && !contains(var.allowed_cidrs, "::/0")`. The error text must not contain `default`. User-id validation `condition` is `can(regex("^[A-Za-z0-9_]+$", var.sklm_admin_user))` and the same for `var.db2_admin_user`.

`data.tf`: only the five data sources in Interfaces. `data.ibm_cis_domain.zone` uses `cis_id = data.ibm_cis.odf_qe.id` and `domain = var.dns_zone`. SSH data sources use `var.ssh_key_name` and `var.shared_ssh_key_name`. Image data source uses `var.image_name`. No `resource` blocks.

`locals.tf`: `fqdn = "${var.dns_record_name}.${var.dns_zone}"`.

`terraform.tfvars.example`: `ibmcloud_api_key = "CHANGE_ME"`, `ssh_private_key_path = "CHANGE_ME"`, `sklm_admin_password = "CHANGE_ME"`, `db2_admin_password = "CHANGE_ME"`, `allowed_cidrs = ["203.0.113.10/32"]`. No other secret values.

`.gitignore`: `.terraform/`, `*.tfstate`, `*.tfstate.*`, `*.tfvars`, `crash.log`, `override.tf`, `override.tf.json`, `templates/SKLM_Silent_Linux_Resp.xml`.

- [ ] **Step 4: Run the test and validate**

Run: `python3 -m unittest tests/test_existing_objects.py -v`

Expected: PASS

Run: `terraform fmt -check -recursive && terraform init -backend=false && terraform validate`

Expected: validate succeeds. Init may download providers. Do not set a real API key for this step.

- [ ] **Step 5: Commit**

If `git rev-parse` fails, skip this step. Do not `git init`.

```bash
git add versions.tf variables.tf data.tf locals.tf terraform.tfvars.example .gitignore tests/test_existing_objects.py
git commit -m "$(cat <<'EOF'
feat: look up existing ODF QE objects without managing them

EOF
)"
```

### Task 2: New VPC network

**Files:**
- Create: `network.tf`
- Modify: `locals.tf`
- Test: `tests/test_network.py`

**Interfaces:**
- Consumes: `data.ibm_resource_group.odf_qe.id`, `var.zone`, `var.allowed_cidrs`
- Produces: `ibm_is_vpc.gklm`, `ibm_is_public_gateway.gklm`, `ibm_is_subnet.gklm`, `ibm_is_security_group.gklm`, `ibm_is_security_group_rule.ingress`, `ibm_is_security_group_rule.egress`, `local.gklm_ingress`

- [ ] **Step 1: Write the failing test**

```python
import re
import unittest
from pathlib import Path

def collapsed_tf():
    root = Path(__file__).resolve().parents[1]
    text = "\n".join(path.read_text() for path in sorted(root.glob("*.tf")))
    return re.sub(r"\s+", " ", text)

class NetworkTest(unittest.TestCase):
    def test_new_vpc_names_and_ingress_ports(self):
        text = collapsed_tf()
        for required in (
            'resource "ibm_is_vpc" "gklm"',
            'name = "ocs-qe-gklm-vpc"',
            'address_prefix_management = "auto"',
            'name = "ocs-qe-gklm-pgw"',
            'name = "ocs-qe-gklm-subnet"',
            "total_ipv4_address_count = 256",
            'name = "ocs-qe-gklm-sg"',
            "setproduct(var.allowed_cidrs, [22, 9443, 5696])",
        ):
            self.assertIn(required, text)
        for closed in ("1441", "3801", "9080", "50100"):
            self.assertNotIn(closed, text)
        self.assertEqual(text.count('resource "ibm_is_vpc"'), 1)

    def test_ingress_uses_allowed_cidrs_and_egress_is_open(self):
        raw = "\n".join(
            path.read_text()
            for path in sorted(Path(__file__).resolve().parents[1].glob("*.tf"))
        )
        ingress = raw.split('resource "ibm_is_security_group_rule" "ingress"', 1)[1].split("\nresource ", 1)[0]
        egress = raw.split('resource "ibm_is_security_group_rule" "egress"', 1)[1].split("\nresource ", 1)[0]
        self.assertIn("each.value.cidr", ingress)
        self.assertNotIn("0.0.0.0/0", ingress)
        self.assertIn('direction = "outbound"', re.sub(r"\s+", " ", egress))
        self.assertIn('remote = "0.0.0.0/0"', re.sub(r"\s+", " ", egress))
```

Put `ibm_is_security_group_rule.egress` last in `network.tf`. The ingress block must not contain `0.0.0.0/0`.

- [ ] **Step 2: Run the test and confirm it fails**

Run: `python3 -m unittest tests/test_network.py -v`

Expected: FAIL because `network.tf` does not exist.

- [ ] **Step 3: Add `local.gklm_ingress` and `network.tf`**

In `locals.tf`:

```hcl
gklm_ingress = {
  for pair in setproduct(var.allowed_cidrs, [22, 9443, 5696]) :
  "${pair[0]}-${pair[1]}" => {
    cidr = pair[0]
    port = pair[1]
  }
}
```

`network.tf` resources, each with `resource_group = data.ibm_resource_group.odf_qe.id` where the provider accepts it:

- `ibm_is_vpc.gklm`: `name = "ocs-qe-gklm-vpc"`, `address_prefix_management = "auto"`.
- `ibm_is_public_gateway.gklm`: `name = "ocs-qe-gklm-pgw"`, `vpc = ibm_is_vpc.gklm.id`, `zone = var.zone`.
- `ibm_is_subnet.gklm`: `name = "ocs-qe-gklm-subnet"`, `vpc = ibm_is_vpc.gklm.id`, `zone = var.zone`, `total_ipv4_address_count = 256`, `public_gateway = ibm_is_public_gateway.gklm.id`.
- `ibm_is_security_group.gklm`: `name = "ocs-qe-gklm-sg"`, `vpc = ibm_is_vpc.gklm.id`.
- `ibm_is_security_group_rule.ingress`: `for_each = local.gklm_ingress`, `group = ibm_is_security_group.gklm.id`, `direction = "inbound"`, `remote = each.value.cidr`, `tcp { port_min = each.value.port, port_max = each.value.port }`.
- `ibm_is_security_group_rule.egress`: `group = ibm_is_security_group.gklm.id`, `direction = "outbound"`, `remote = "0.0.0.0/0"`.

No other VPC, subnet, or security group. Do not attach or modify a default security group that belongs to another VPC.

- [ ] **Step 4: Run the test and validate**

Run: `terraform fmt -recursive && python3 -m unittest tests/test_network.py tests/test_existing_objects.py -v && terraform validate`

Expected: both test modules PASS and validate succeeds.

- [ ] **Step 5: Commit**

Skip when `git rev-parse` fails. Do not `git init`.

```bash
git add network.tf locals.tf tests/test_network.py
git commit -m "$(cat <<'EOF'
feat: add a dedicated VPC for the GKLM server

EOF
)"
```

### Task 3: Server, floating IP, and DNS name

**Files:**
- Create: `compute.tf`
- Create: `dns.tf`
- Create: `outputs.tf`
- Create: `templates/cloud-init.yaml.tftpl`
- Test: `tests/test_compute_dns.py`

**Interfaces:**
- Consumes: `ibm_is_vpc.gklm.id`, `ibm_is_subnet.gklm.id`, `ibm_is_security_group.gklm.id`, `data.ibm_is_image.rhel.id`, `data.ibm_is_ssh_key.primary.id`, `data.ibm_is_ssh_key.shared.id`, `data.ibm_resource_group.odf_qe.id`, `data.ibm_cis.odf_qe.id`, `data.ibm_cis_domain.zone.domain_id`, `local.fqdn`, `var.instance_profile`, `var.dns_record_name`
- Produces: `ibm_is_instance.gklm`, `ibm_is_floating_ip.gklm`, `ibm_cis_dns_record.gklm`, outputs `fqdn`, `floating_ip`, `private_ip`, `ui_url`, `kmip_endpoint`. Cloud-init template variable `fqdn` only.

- [ ] **Step 1: Write the failing test**

```python
import re
import unittest
from pathlib import Path

def collapsed_tf():
    root = Path(__file__).resolve().parents[1]
    parts = [path.read_text() for path in sorted(root.glob("*.tf"))]
    cloud = root / "templates" / "cloud-init.yaml.tftpl"
    if cloud.exists():
        parts.append(cloud.read_text())
    return re.sub(r"\s+", " ", "\n".join(parts))

class ComputeDnsTest(unittest.TestCase):
    def test_fqdn_instance_and_single_record(self):
        text = collapsed_tf()
        for required in (
            'fqdn = "${var.dns_record_name}.${var.dns_zone}"',
            'resource "ibm_is_instance" "gklm"',
            'name = "ocs-qe-gklm"',
            "profile = var.instance_profile",
            "size = 100",
            'name = "ocs-qe-gklm-fip"',
            "name = var.dns_record_name",
            'type = "A"',
            "proxied = false",
            "ttl = 300",
            'value = "https://${local.fqdn}:9443"',
            'value = "${local.fqdn}:5696"',
            "security_groups = [ibm_is_security_group.gklm.id]",
            "primary_ipv4_address",
        ):
            self.assertIn(required, text)
        self.assertEqual(text.count('resource "ibm_is_instance"'), 1)
        self.assertEqual(text.count('resource "ibm_cis_dns_record"'), 1)

    def test_cloud_init_has_no_secrets(self):
        text = (Path(__file__).resolve().parents[1] / "templates" / "cloud-init.yaml.tftpl").read_text()
        for secret in ("password", "api_key", "CHANGE_ME", "sklm_admin", "db2_admin"):
            self.assertNotIn(secret, text.lower())
        for required in ("${fqdn}", "SELINUX=disabled", "umask 022", "libaio", "compat-libstdc++", "bash"):
            self.assertIn(required, text)
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `python3 -m unittest tests/test_compute_dns.py -v`

Expected: FAIL because `compute.tf` is absent.

- [ ] **Step 3: Add cloud-init, the instance, the floating IP, the record, and outputs**

`templates/cloud-init.yaml.tftpl` is cloud-config. It sets hostname and fqdn to `${fqdn}`, `preserve_hostname: true`, writes `SELINUX=disabled`, runs `setenforce 0` and `umask 022`, and installs `bash`, `libaio`, and `compat-libstdc++`. The only template variable is `fqdn`. No passwords, API key, or installer path.

`compute.tf`:

- `ibm_is_instance.gklm`: `name = "ocs-qe-gklm"`, `vpc = ibm_is_vpc.gklm.id`, `zone = var.zone`, `profile = var.instance_profile`, `image = data.ibm_is_image.rhel.id`, `keys = [data.ibm_is_ssh_key.primary.id, data.ibm_is_ssh_key.shared.id]`, `resource_group = data.ibm_resource_group.odf_qe.id`, `user_data = templatefile("${path.module}/templates/cloud-init.yaml.tftpl", { fqdn = local.fqdn })`.
- `primary_network_interface`: `name = "ocs-qe-gklm-nic"`, `subnet = ibm_is_subnet.gklm.id`, `security_groups = [ibm_is_security_group.gklm.id]`.
- `boot_volume`: `name = "ocs-qe-gklm-boot"`, `size = 100`.
- `ibm_is_floating_ip.gklm`: `name = "ocs-qe-gklm-fip"`, `target = ibm_is_instance.gklm.primary_network_interface[0].id`, `resource_group = data.ibm_resource_group.odf_qe.id`.

`dns.tf` `ibm_cis_dns_record.gklm`: `cis_id = data.ibm_cis.odf_qe.id`, `domain_id = data.ibm_cis_domain.zone.domain_id`, `name = var.dns_record_name`, `type = "A"`, `content = ibm_is_floating_ip.gklm.address`, `ttl = 300`, `proxied = false`. This is the only DNS record resource.

`outputs.tf`: `fqdn = local.fqdn`, `floating_ip = ibm_is_floating_ip.gklm.address`, `private_ip = ibm_is_instance.gklm.primary_network_interface[0].primary_ipv4_address`, `ui_url = "https://${local.fqdn}:9443"`, `kmip_endpoint = "${local.fqdn}:5696"`. One `ibm_is_instance` resource in the module.

- [ ] **Step 4: Run the test and validate**

Run: `terraform fmt -recursive && python3 -m unittest tests/test_compute_dns.py tests/test_existing_objects.py tests/test_network.py -v && terraform validate`

Expected: PASS and validate succeeds.

- [ ] **Step 5: Commit**

Skip when `git rev-parse` fails. Do not `git init`.

```bash
git add compute.tf dns.tf outputs.tf templates/cloud-init.yaml.tftpl tests/test_compute_dns.py
git commit -m "$(cat <<'EOF'
feat: add the GKLM server and its DNS name

EOF
)"
```

### Task 4: Silent install from the local tar

**Files:**
- Create: `install.tf`
- Create: `templates/install-gklm.sh.tftpl`
- Test: `tests/test_install.py`

**Interfaces:**
- Consumes: `ibm_is_floating_ip.gklm.address`, `ibm_is_instance.gklm.id`, `var.ssh_private_key_path`, `var.installer_tar`, `var.sklm_admin_user`, `var.sklm_admin_password`, `var.db2_admin_user`, `var.db2_admin_password`
- Produces: `null_resource.gklm_install`, `null_resource.gklm_install_after_reboot`

- [ ] **Step 1: Write the failing test**

```python
import unittest
from pathlib import Path

class InstallTest(unittest.TestCase):
    def test_install_is_local_and_accepts_the_license(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "templates" / "install-gklm.sh.tftpl").read_text()
        install = (root / "install.tf").read_text()
        cloud = (root / "templates" / "cloud-init.yaml.tftpl").read_text()
        self.assertIn("/opt/gklm-install", script)
        self.assertIn("-acceptLicense", script)
        self.assertIn("SKLM_Silent_Linux_Resp.xml", script)
        self.assertIn("silent_install.sh", script)
        self.assertIn("reboot-required", script)
        self.assertIn("install-complete", script)
        self.assertIn("9443", script)
        self.assertNotIn("sklm_admin_password", script)
        self.assertNotIn("db2_admin_password", script)
        self.assertNotIn("ibmcloud_api_key", script)
        for secret in ("password", "api_key"):
            self.assertNotIn(secret, cloud.lower())
        self.assertIn('resource "null_resource" "gklm_install"', install)
        self.assertIn('resource "null_resource" "gklm_install_after_reboot"', install)
        self.assertIn("file(var.ssh_private_key_path)", install)
        self.assertIn('user        = "root"', install)
        self.assertIn("var.installer_tar", install)
        managed = "\n".join(path.read_text() for path in sorted(root.glob("*.tf")))
        for forbidden in (
            'resource "ibm_resource_group"',
            'resource "ibm_cis"',
            'resource "ibm_cis_domain"',
            "odf-qe-vpc",
        ):
            self.assertNotIn(forbidden, managed)
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `python3 -m unittest tests/test_install.py -v`

Expected: FAIL because `install.tf` is absent.

- [ ] **Step 3: Read the sample response file, then add the install script**

List `var.installer_tar`'s default archive and find `SKLM_Silent_Linux_Resp.xml`. Record that file's real `data key` names. If macOS returns `Operation not permitted` for `~/Downloads`, stop this task and ask the operator to copy that XML into `templates/`. Do not invent key names.

`templates/install-gklm.sh.tftpl` has no password template variables. It reads `SKLM_ADMIN_USER`, `SKLM_ADMIN_PASSWORD`, `DB2_ADMIN_USER`, and `DB2_ADMIN_PASSWORD` from the environment.

Script behavior:

1. `set -euo pipefail`. Work only under `/opt/gklm-install`.
2. Extract the tar there when the tree is not already extracted.
3. Copy `SKLM_Silent_Linux_Resp.xml` to `/opt/gklm-install/response.xml`.
4. Encrypt both passwords with the archive's `imcl encryptString`.
5. Set both repository locations in `response.xml` to the extracted tree, using the two locations the sample file already has.
6. Set the admin and Db2 user keys from the environment. Set the password keys to the ciphertext. Set the sample file's fresh-install flag so this is not a migration.
7. Run `./silent_install.sh /opt/gklm-install/response.xml -acceptLicense` as root.
8. If `/var/ibm/InstallationManager/logs` asks for a reboot and nothing is listening on TCP `9443`, write `/opt/gklm-install/reboot-required` and `shutdown -r +1`.
9. If TCP `9443` accepts connections, write `/opt/gklm-install/install-complete`.

`install.tf`:

- `null_resource.gklm_install` depends on `ibm_is_floating_ip.gklm` and `ibm_cis_dns_record.gklm`. Triggers: `ibm_is_instance.gklm.id` and `sha256` of each password. Connection: `host = ibm_is_floating_ip.gklm.address`, `user = "root"`, `private_key = file(var.ssh_private_key_path)`, `timeout = "10m"`.
- One `file` provisioner copies `source = var.installer_tar` to `/opt/gklm-install/gklm_v51_linux_1.tar.gz`. Another uses `content = templatefile("${path.module}/templates/install-gklm.sh.tftpl", {})` and `destination = "/opt/gklm-install/install-gklm.sh"`.
- `remote-exec` exports the four environment variables from the four variables, then runs `bash /opt/gklm-install/install-gklm.sh`.
- `null_resource.gklm_install_after_reboot` depends on `null_resource.gklm_install`, uses the same connection, and runs the script again only when `/opt/gklm-install/reboot-required` exists and `/opt/gklm-install/install-complete` does not.

Passwords appear in `install.tf` only as those exports. They do not appear in `user_data` or in either template.

- [ ] **Step 4: Run the tests and validate**

Run: `terraform fmt -recursive && python3 -m unittest discover -s tests -v && terraform validate`

Expected: every test PASS and validate succeeds.

- [ ] **Step 5: Commit**

Skip when `git rev-parse` fails. Do not `git init`.

```bash
git add install.tf templates/install-gklm.sh.tftpl tests/test_install.py
git commit -m "$(cat <<'EOF'
feat: install GKLM silently from the local archive

EOF
)"
```
