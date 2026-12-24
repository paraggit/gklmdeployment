# IBM Guardium Key Lifecycle Manager on IBM Cloud

Terraform creates one GKLM 5.1 server in a new VPC and installs it from a local archive. The UI and KMIP use the server’s floating IP. This configuration does not create a DNS name and does not use IBM Cloud Internet Services.

| | |
|---|---|
| UI | `https://<floating-ip>:9443` |
| Admin REST API | `https://<floating-ip>:443`, forwarded to 9443. See [Reaching the admin API through a proxy](#reaching-the-admin-api-through-a-proxy) |
| KMIP | `<floating-ip>:5696` |
| SSH | port 22, user `root`, using `ssh_private_key_path` |
| Region / zone | `us-south` / `us-south-2` |

`terraform apply` runs IBM’s silent installer with `-acceptLicense`. That accepts the GKLM license.

The install copies about 4.7 GB to the guest, reboots once so SELinux is off, and can run for more than an hour. Leave the session running until apply finishes.

## What must already exist

These objects are read only. This configuration does not create or delete them.

| Object | Default name |
|---|---|
| Resource group | `odf-qe` |
| SSH keys | `ocs4-jenkins` and `openshift-dev` |
| Image | `ibm-redhat-9-6-minimal-amd64-1` |

`ssh_private_key_path` must be the private key for one of those two SSH keys. Terraform connects as `root` to copy the archive and run the installer.

The machine running Terraform must be able to reach the guest. By default `detect_my_ip` resolves this machine's public address at plan time and allows that `/32`, so an ISP that reassigns your address between applies does not lock you out. `allowed_cidrs` adds further sources. Together they are the only sources allowed to reach ports 22, 9443, and 5696.

## What this creates

| Name | Resource |
|---|---|
| `ocs-qe-gklm-vpc` | VPC with automatic address prefixes |
| `ocs-qe-gklm-pgw` | Public gateway |
| `ocs-qe-gklm-subnet` | Subnet, 256 addresses |
| `ocs-qe-gklm-sg` | Security group |
| `ocs-qe-gklm` | RHEL 9.6 VSI, profile `bx2-4x16`, 100 GB boot volume |
| `ocs-qe-gklm-fip` | Floating IP |

Inbound TCP is limited to ports 22, 9443, and 5696 from the detected address plus `allowed_cidrs`, and to `admin_proxy_port` where that is enabled. Other GKLM ports, including 1441, 3801, 9080, and 50100, stay closed. Outbound traffic is open.

There is no VPC peering to `odf-qe-vpc`. This is a single server, not a multi-master cluster.

## Requirements

- Terraform `>= 1.5.0`
- IBM Cloud provider `IBM-Cloud/ibm` `>= 1.70.0, < 2.0.0`
- `hashicorp/null` `~> 3.2`
- `hashicorp/http` `~> 3.4`
- An IBM Cloud API key that can create VPC resources in the resource group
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

**`db2_admin_password` is stricter than the above.** Db2 accepts only letters,
digits, and `@ ~ + _ : /` — it must contain at least one of those specials and
nothing outside that set. A password Db2 accepts is also valid for GKLM, so the
simplest choice is one value that satisfies both.

Terraform enforces this, because Db2 does not fail fast. Both prerequisite
checks pass, the installer runs, and only then does it stop with:

```text
CTGKM9116E - Invalid Db2 password. Db2 password must contain only
alphanumeric or any of the following special characters @ ~ + _ : /
```

A value that passes plan can still be rejected later if it repeats one character three times (`aaa`, `111`). GKLM’s own policy describes that repeat limit. This check does not rotate a password after GKLM is already installed. A later apply with a different password stops with an already-installed error and leaves the original passwords in place.

Example that passes the Terraform check: `Qkzmw12!`

### Optional

| Variable | Default | Description |
|---|---|---|
| `region` | `us-south` | IBM Cloud region. |
| `zone` | `us-south-2` | Zone for the gateway, subnet, and VSI. |
| `resource_group_name` | `odf-qe` | Existing resource group. |
| `ssh_key_name` | `ocs4-jenkins` | Existing VPC SSH key attached to the VSI. |
| `shared_ssh_key_name` | `openshift-dev` | Second existing VPC SSH key attached to the VSI. |
| `image_name` | `ibm-redhat-9-6-minimal-amd64-1` | Existing VPC image. |
| `instance_profile` | `bx2-4x16` | VSI profile. |
| `detect_my_ip` | `true` | Resolve this machine's public address at plan time and allow that `/32`. Set to `false` in an environment with no outbound internet, and list the address in `allowed_cidrs` instead. |
| `ip_lookup_url` | `https://api.ipify.org` | Service used by `detect_my_ip`. Must be `https` and must return a bare IPv4 address in the body. |
| `allowed_cidrs` | `[]` | Extra CIDRs allowed to reach ports 22, 9443, and 5696, merged with the detected address. `0.0.0.0/0` and `::/0` are rejected. |
| `kmip_client_cidrs` | `[]` | CIDRs allowed to reach **port 5696 only**. For key clients such as an OpenShift cluster, which must not reach SSH or the admin UI. `0.0.0.0/0` and `::/0` are rejected. See below. |
| `public_ports` | `[]` | Ports served to the **whole internet**, for access that does not depend on your current address. Only `22`, `443`, `6443`, `9443`, `5696` may be named. Read the warning below first. |
| `admin_proxy_port` | `443` | Port the admin REST API is republished on, for clients behind an HTTP proxy that refuses `CONNECT` to 9443. `443` or `6443`; `0` switches the forwarder off. See below. |
| `cos_instance_name` | `ODF-QE-IBM-COS` | Existing COS service instance holding the installer bucket. |
| `installer_cos_bucket` | `odf-qe-gklm-installers` | Private bucket this stack creates for the archive. |
| `installer_cos_object` | `gklm_v51_linux_1.tar.gz` | Object key of the archive inside that bucket. |
| `installer_cos_endpoint` | `s3.direct.us-south.cloud-object-storage.appdomain.cloud` | COS endpoint. `s3.direct` keeps the pull on IBM's network. |
| `sklm_admin_user` | `sklmadmin` | GKLM admin user. Letters, digits, and underscores only. |
| `db2_admin_user` | `sklmdb51` | Db2 user and instance name. At most 8 characters. Letters, digits, and underscores only. |

### Public access, independent of your address

`detect_my_ip` resolves your address when Terraform runs, so a rule that was
correct at apply time goes stale the moment an ISP reassigns you. The symptom
is that *everything* times out, SSH included, rather than being refused. The
cure is another `terraform apply`, which takes about 30 seconds and moves only
security group rules.

Where that is not acceptable, name the ports in `public_ports`:

```hcl
public_ports = [9443]
```

This is the only way to open the internet. `allowed_cidrs` keeps rejecting
`0.0.0.0/0`, so a stray entry there still fails the plan, and exposure stays a
named decision visible in a diff rather than a widened CIDR nobody notices.

**Understand what each port costs before naming it.**

| Port | What goes public |
|---|---|
| `9443` | The GKLM admin login page. GKLM locks an account after 3 failed attempts (`tklm.lockout.attempts=3`), so anyone who can reach it can lock the administrator out, without needing to guess correctly. |
| `5696` | The key serving port. KMIP here demands a client certificate, so it is the least exposed of the three, but it is still the key server on the open internet. |
| `22` | SSH. Key authentication only, no passwords. It does **not** need to be public for Terraform to work: `detect_my_ip` re-adds your current address at every plan, so apply always has a route in. |
| `443` | The same endpoint as `9443`, reached through the forwarder, so it carries the same lockout risk. Naming it adds a port rather than a new service; if `9443` is not public, this is what replaces it for proxied clients. |

Remember what this host is. GKLM holds the keys that decrypt your cluster's
volumes; an exposure here is not equivalent to exposing an application server.
Prefer, in order: a VPN or jump host with a stable egress address listed in
`allowed_cidrs`; then `9443` alone; and only then anything wider.

A per address rule for a port that is also in `public_ports` is redundant
rather than conflicting. Both rules exist, the keys differ by CIDR, and the
widest one decides.

### Reaching the admin API through a proxy

GKLM serves both the UI and the admin REST API on 9443, from Liberty's
`defaultHttpEndpoint`. A client that has no direct egress and must use an HTTP
proxy often cannot reach that port at all, because proxies allow `CONNECT`
only to a short list of ports.

This is what ocs-ci hit. Its deploys run on Jenkins runners whose only way out
is `squid.corp.redhat.com:3128`. Probing that proxy, per port, for this host:

```
443    ALLOWED by squid, no listener on GKLM
6443   ALLOWED by squid, no listener on GKLM
9443   DENIED by squid (403, port not in CONNECT allowlist)
5696   DENIED by squid (403, port not in CONNECT allowlist)
```

So a deploy pointed at 9443 fails before a packet reaches this host:

```
urllib3 ProxyError('Unable to connect to proxy',
                   OSError('Tunnel connection failed: 403 Forbidden'))
```

and taking the proxy out of the path only swaps that for a timeout, because
the runner has no route of its own:

```
ConnectTimeoutError('Connection to <floating-ip> timed out')
```

`admin_proxy_port` republishes the 9443 endpoint on a port the proxy will
carry. `systemd-socket-proxyd` does the forwarding: it ships with systemd, so
nothing is installed, and it moves TCP bytes untouched, so Liberty still
terminates TLS and presents its own certificate. Nothing on that path holds a
key or a certificate.

Liberty's own `httpsPort` is deliberately left at 9443. The GKLM installer
owns `server.xml`, and changing it would move the UI along with the API.

The port has to be reachable as well as listening, so name it in
`public_ports` or cover it with `allowed_cidrs`. A proxy's egress address is
usually not fixed, which is what makes `public_ports` the practical choice:

```hcl
admin_proxy_port = 443
public_ports     = [22, 443, 9443, 5696]
```

Point the client at that port. For ocs-ci, in the Jenkins job's
`YAML_TEXT_CONFIG`:

```yaml
AUTH:
  gklm:
    GKLM_ENDPOINT: <floating-ip>
    GKLM_ADMIN_PORT: 443
    GKLM_PORT: 5696
```

`terraform output admin_api_endpoint` prints the host and port to use.

KMIP needs none of this. That traffic goes from the ODF pods in IBM Cloud
straight to 5696 on this host and never meets a corporate proxy, which is why
5696 being denied by squid does not matter.

### Allowing an OpenShift cluster to reach KMIP

A cluster using GKLM for PV encryption reaches it over the public internet
whenever the two live in different VPCs. On IBM Cloud the cluster's pods leave
through the **public gateway NAT address of their zone**, which is not the node
address: nodes are private, `10.x`, and never appear as the source.

Find one address per zone:

```bash
oc run egress-check --rm -it --restart=Never \
  --image=registry.access.redhat.com/ubi9/ubi-minimal \
  --overrides='{"spec":{"nodeName":"<a-worker-in-that-zone>"}}' \
  -- curl -s https://api.ipify.org
```

List **every** zone in `kmip_client_cidrs`. A CSI pod can be scheduled anywhere,
so a missing zone does not fail cleanly: encryption works for some PVs and
times out for others depending on where the provisioner happened to run.

```hcl
kmip_client_cidrs = [
  "203.0.113.10/32", # zone 1
  "203.0.113.11/32", # zone 2
  "203.0.113.12/32", # zone 3
]
```

These get port 5696 and nothing else. Keep them out of `allowed_cidrs`, which
also opens SSH and the admin UI.

When the allowlist is missing the cluster, the CSI provisioner reports:

```text
failed to dial kmip connection endpoint:
dial tcp <floating-ip>:5696: connect: connection timed out
```

A *timeout* means the security group dropped the packet. A listener that is
down gives `connection refused` instead. Confirm by testing another port from
the same pod: if 22, 443 and 9443 also time out while an unrelated host is
reachable, the cluster's own networking is fine and the allowlist is the cause.

### The KMIP server certificate needs an IP SAN

Opening the port is not enough. Once TCP connects, the next failure is:

```text
tls: failed to verify certificate: x509: cannot validate certificate for
<floating-ip> because it doesn't contain any IP SANs
```

ceph-csi is written in Go, and Go has required Subject Alternative Names since
1.15. It never falls back to the Common Name. GKLM's own certificate creation,
in the UI and over REST, does **not** attach a SAN: the `san` parameter on the
self-signed create is accepted and then silently ignored. So a certificate
GKLM generates for itself can never satisfy a Go KMIP client addressed by IP.

Setting `TLS_SERVER_NAME` in `csi-kms-connection-details` does not help either.
It changes *which* name is checked, and the certificate has no SAN of any kind.

Generate the certificate outside GKLM and import it. On the guest:

```bash
cat > /opt/gklm-certs/san.cnf <<'CNF'
[req]
distinguished_name = dn
x509_extensions    = v3
prompt             = no
[dn]
CN = odf kmip
[v3]
basicConstraints = critical,CA:FALSE
keyUsage         = critical,digitalSignature,keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName   = IP:<floating-ip>, DNS:ocs-qe-gklm
CNF

openssl req -x509 -newkey rsa:2048 -sha256 -days 1095 -nodes \
  -keyout kmip-san.key -out kmip-san.crt -config san.cnf
openssl pkcs12 -export -inkey kmip-san.key -in kmip-san.crt \
  -name gklm-kmip-ip -out kmip-san.p12 -passout pass:<p12-password>
```

Import it as the key-serving certificate. `usageSubtype=KEYSERVING_TLS` is the
KMIP listener; `SERVERGUI_TLS` would be the 9443 UI instead:

```bash
curl -sk -X POST "https://localhost:9443/GKLM/rest/v1/system/certificates/keystore/import" \
  -H "Authorization: SKLMAuth UserAuthId=$AUTH" \
  -F "file=@/opt/gklm-certs/kmip-san.p12" \
  --form-string "password=<p12-password>" \
  --form-string "newAlias=gklm-kmip-ip" \
  --form-string "usageSubtype=KEYSERVING_TLS"
```

The import sets `config.keystore.ssl.certalias` and GKLM starts serving the new
certificate immediately. **No restart is needed**, which matters because
`wasgklm51.service` declares no `ExecStop`: `systemctl restart wasgklm51` runs a
no-op stop, then fails to start an already-running server and leaves the unit
in `failed` state while GKLM keeps running. Use `systemctl reset-failed
wasgklm51` if that happens. Boot is unaffected.

Confirm what is actually on the wire, not what GKLM reports. Its
`certificate_subject_alternate_name` column stays `[]` for an imported
certificate even when the SAN is present:

```bash
openssl s_client -connect <floating-ip>:5696 </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -ext subjectAltName
```

Finally point the cluster at the new certificate, which is self-signed and so
is its own CA:

```bash
oc -n openshift-storage patch secret <kmip-secret> --type=json \
  -p "[{\"op\":\"replace\",\"path\":\"/data/CA_CERT\",\"value\":\"$(base64 -w0 kmip-san.crt)\"}]"
```

The certificate is pinned to the floating IP. Recreating the VSI or otherwise
changing `floating_ip` means reissuing it and updating `CA_CERT` again.

### The KMIP client needs a symmetric key of its own

With TLS working, the next failure is an authorization one:

```text
result reason "PermissionDenied"
CTGKM3090E The KMIP user is not authorized to access the target object.
```

With `USE_CRYPTO_RPC: "false"`, ceph-csi does not ask GKLM to encrypt anything.
It performs a KMIP **Get** for the object named by `UNIQUE_IDENTIFIER` and
wraps the passphrase locally. So that identifier must be a symmetric key the
client is allowed to read.

Two things go wrong here, and the error text names neither:

1. `UNIQUE_IDENTIFIER` can end up pointing at the **public key of GKLM's own
   TLS certificate**. It is a `KEY-…` UUID and looks plausible, but it is an
   RSA `PUBLIC_KEY` with usage `SSLSERVER`, not key material for wrapping.
2. A KMIP client registered with only a certificate owns no objects
   (`managedObjectCount: 0`), so it is not authorized for anything.

GKLM's audit log is what tells you which of the two you have. It names the
object and the decision, unlike the message the client receives:

```bash
grep -iE 'kmip|denied|3090' \
  /opt/IBM/WebSphere/Liberty/products/sklm/logs/audit/sklm_audit.log | tail -25
```

```text
resource=[name=PUBLIC_KEY;type=KMIP;Alias=gklm-kmip-server;Error=Authorization;
          UUID=KEY-…]
access decision=denied   access decision reason=authzRuleUnauthorized
```

Create a key that belongs to the client. This single call both generates the
key and associates it, which is what grants access — `prefixName` must be
exactly 3 characters or it fails with `CTGKM0425E`:

```bash
curl -sk -X POST "https://localhost:9443/GKLM/rest/v1/objects/symmetrickey" \
  -H "Content-Type: application/json" \
  -H "Authorization: SKLMAuth UserAuthId=$AUTH" \
  -d '{"clientName":"<client>","prefixName":"odf","numberOfObjects":"1",
       "algorithm":"AES","bitLength":"256","cryptoUsageMask":"Encrypt_Decrypt"}'
```

It returns the new UUID. Confirm the client now owns it, then put that UUID in
the cluster secret:

```bash
curl -sk "https://localhost:9443/GKLM/rest/v1/clients" \
  -H "Authorization: SKLMAuth UserAuthId=$AUTH"     # managedObjectCount: 1

oc -n openshift-storage patch secret <kmip-secret> --type=json \
  -p '[{"op":"replace","path":"/data/UNIQUE_IDENTIFIER","value":"'"$(printf %s "$UUID" | base64 -w0)"'"}]'
```

### Staging the installer archive

The guest pulls `gklm_v51_linux_1.tar.gz` from COS rather than taking it over
SSH. A 4.8 GB upload through the `file` provisioner runs for well over an hour
from a laptop, cannot resume, and fails outright if the connection drops.
In-region from COS it is a few minutes.

Upload once, after the first `terraform apply` has created the bucket:

```bash
ibmcloud plugin install cloud-object-storage
ibmcloud cos config region --region us-south
ibmcloud cos upload \
  --bucket odf-qe-gklm-installers \
  --key gklm_v51_linux_1.tar.gz \
  --file bin/gklm_v51_linux_1.tar.gz
```

`ibmcloud cos upload` is multipart and retries, so unlike the provisioner it
survives a dropped connection. Uploading from a machine in `us-south` is far
quicker than from a laptop.

Then record the digest so the guest can verify what it downloaded:

```bash
shasum -a 256 bin/gklm_v51_linux_1.tar.gz
```

Put that value in `installer_sha256`. The archive matches `bin/*.tar.gz` and is
not committed.

Minimal `terraform.tfvars`:

```hcl
ibmcloud_api_key     = "your-api-key"
ssh_private_key_path = "/path/to/ocs4-jenkins"
sklm_admin_password  = "Qkzmw12!"
db2_admin_password   = "Qkzmw12!"
installer_sha256     = "611b7ddf…"
```

Your own public address is allowed automatically, so `allowed_cidrs` can stay unset. If plan fails with "No usable ingress CIDR", the lookup returned nothing usable: check outbound internet access, or set `detect_my_ip = false` and list your address in `allowed_cidrs`.

## Deploy

From this directory:

```bash
terraform init
terraform plan
terraform apply
```

`terraform plan` shows the VPC, server, and floating IP. The silent install runs during apply, after the guest reboots with SELinux disabled.

When apply completes:

```bash
terraform output
```

| Output | Meaning |
|---|---|
| `floating_ip` | Public address |
| `private_ip` | Address on `ocs-qe-gklm-subnet` |
| `ui_url` | `https://<floating-ip>:9443` |
| `kmip_endpoint` | `<floating-ip>:5696` |
| `admin_api_endpoint` | `<floating-ip>:<admin_proxy_port>`, what a client should use for the REST API. Falls back to `:9443` when the forwarder is off |

Sign in to the UI as `sklmadmin` (or `sklm_admin_user`) with `sklm_admin_password`.

State is local. `terraform.tfstate` contains the API key and both passwords. It is gitignored. Do not commit `terraform.tfvars`, the archive, or `*.tfstate`.

A second apply with the same server and the same passwords does not install GKLM again. Replacing the VSI runs the install on the new guest.

## Troubleshooting SSH

Two different failures look similar from the Terraform output. Tell them apart by the error text:

| Symptom | Cause | Fix |
|---|---|---|
| `ssh: connect to host … port 22: Operation timed out` | The security group drops your packets. Your public address is not in the allowlist. | `detect_my_ip` handles this. If it is off, put your current address in `allowed_cidrs`. A timeout on *every* port, 9443 included, confirms it is the filter and not sshd. |
| `Permission denied (publickey…)` | The guest has no matching `authorized_keys`. | Covered by the `ssh_authorized_keys` block in `templates/cloud-init.yaml.tftpl`. See below. |

### Why cloud-init writes the keys itself

When `user_data` is supplied, cloud-init on these IBM VPC images identifies the
datasource as **`nocloud`**, not IBM's own. Confirmed on the guest:

```
$ cloud-init query v1.public_ssh_keys
[]
$ cloud-init query v1.platform
nocloud
```

NoCloud reads `user_data` off the config drive but carries **no provider SSH
keys**, so the keys attached to `ibm_is_instance.keys` never reach cloud-init
and no `authorized_keys` is written for any user. IBM's API still reports the
keys as attached, so the cloud side looks correct while every SSH login is
refused.

`compute.tf` therefore passes the registered public keys into `user_data`, and
the template writes them with `ssh_authorized_keys`. Do not remove that block:
provider-side key injection alone does not work here.

The template also dumps key state to the serial console before the SELinux
reboot. To read it:

```bash
ibmcloud login --apikey <key> -r us-south
ibmcloud is instance-console ocs-qe-gklm
```

Look for the `GKLM DIAG` block. It shows the datasource keys, `/root/.ssh`
contents, and the effective `sshd -T` settings. Public keys only, no secrets.

## Destroy

```bash
terraform plan -destroy
terraform destroy
```

Destroy removes only what this state created:

- VPC `ocs-qe-gklm-vpc`, its public gateway, subnet, and security group
- VSI `ocs-qe-gklm`, its boot volume, and floating IP `ocs-qe-gklm-fip`

The resource group `odf-qe`, both SSH keys, the RHEL image, and `odf-qe-vpc` stay in place. Sharing the `odf-qe` resource group does not put the rest of that group into this state.

Destroy deletes the cloud server. It does not run a GKLM uninstall on a machine you intend to keep. After destroy, the floating IP is released.

## Files that stay out of git

| Path | Why |
|---|---|
| `terraform.tfvars` | API key, passwords, and your CIDRs |
| `*.tfstate` | Same secrets, plus resource ids |
| `bin/*.tar.gz` | GKLM installer archive |
| `templates/SKLM_Silent_Linux_Resp.xml` | Sample response file extracted from the archive |
| `.terraform/` | Provider plugins |
