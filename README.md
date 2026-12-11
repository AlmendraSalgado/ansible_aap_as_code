# How to Use This Repository

## New lab on OpenShift / ROSA (deploy + configure in one run)

`platform.yml` installs the AAP operator on the cluster and creates an
`AnsibleAutomationPlatform` instance. It waits for the gateway, controller, and
EDA APIs to respond, applies your subscription, and then loads the chosen
configuration set from `configs/` (organizations, credentials, projects, inventories, job templates,
EDA, and so on).

```bash
# 1. Install collections (once per laptop)
cp ansible.cfg.example ansible.cfg        # certified + validated hub, then Galaxy; git-ignored
export ANSIBLE_GALAXY_SERVER_CERTIFIED_TOKEN=<hub token> ANSIBLE_GALAXY_SERVER_VALIDATED_TOKEN=<hub token>
ansible-galaxy collection install -r collections/requirements.yml
pip install kubernetes            # needed by kubernetes.core (use the Python that Ansible runs on)

# 2. Fill in the lab details
cp extra_vars.example.yml extra_vars.yml   # extra_vars.yml is git-ignored
#    set openshift_api_url + openshift_bearer_token (or username/password),
#    aap_password, aap_manifest_file, and the secrets your configs/ use

# 3. Run it
ansible-playbook platform.yml -e @extra_vars.yml
```

### Configuration sets

Everything AAP should contain lives under `configs/`, one folder per set. Choose a set with
`aap_config_set` (in `extra_vars.yml` or `-e aap_config_set=<name>`). The default is `default`.

| Set | Contents |
| --- | --- |
| `default` | Projects Ansible Linux, Windows and Networking; `Windows EE` and `Networking EE` (quay.io/asalgado, pulled with `Quay Registry`); `AWS Credential`; `EC2 Instances` machine credential (ec2key); `localhost` and `AWS Inventory` with an EC2 source synced on import; galaxy credentials. No hub or EDA. |
| `servicenow` | ServiceNow demo: AWS, ServiceNow projects and templates, EDA |
| `showcase` | Broad set for testing 2.4 to 2.7: 3 orgs; custom credential types (ServiceNow, Rapid7, API token); 15 fake credentials including a CyberArk lookup; 8 projects; Linux, Windows, network, AWS, GCP and constructed inventories with hosts and groups; 21 job templates with surveys; 3 workflows with approvals; schedules (only the project sync enabled); notifications. Inventory sources aren't synced at import. |
| `edge_demo` | Edge / Image Builder demo on AWS, GCP and OpenShift |
| `test` | Scratch workflow |

To add a set, create a new folder under `configs/`. Only the chosen folder is loaded.

Each set works against AAP 2.4 through 2.7. `configure_automation_controller.yml` detects the
version from the API. On 2.4 it uses `infra.controller_configuration` and maps the 2.5+ names
(`aap_organizations`, `aap_user_accounts`, `aap_teams`, `aap_applications`). Point `aap_hostname`
at the controller URL on 2.4, or at the platform gateway on 2.5 and later:

```bash
ansible-playbook configure_automation_controller.yml -e @extra_vars.yml \
  -e aap_config_set=showcase -e aap_hostname=controller.example.com
```

A set can exclude dispatcher roles with `aap_configuration_dispatcher_exclude_roles` in any of
its files (see `configs/showcase/settings.yml`). Config folders must contain only `.yml` files.

Notes:

- Don't set `aap_hostname` in `extra_vars.yml` when you run `platform.yml`. The playbook reads it from the new route, and an extra var would override it with the old lab's URL.
- You can run it again safely: every step is idempotent, so you can rerun after a failure or after changing `configs/`.
- Hub is off by default because ROSA's default storage is RWO. To enable it, set `aap_hub_enabled: true` and give it an RWX storage class (EFS).
- `deploy_aap_on_openshift.yml` runs only the deploy step. `configure_automation_controller.yml` runs only the configure step against an existing AAP.

## Customer migration: export from AAP 2.4 / 2.5 / 2.6 and import into 2.6 / 2.7 <------ NEEDS TO BE TESTING YET!

`export_aap.yml` connects to the customer's existing AAP and detects the version
(the 2.5+ gateway API or the 2.4 controller API). It then exports with the right tool:

- 2.4: `awx.awx.export`, converted to 2.5+ format by `migrate/formatting.py`
- 2.5+: `infra.aap_configuration_extended.filetree_create`

Both exports then go through `migrate/normalize_configs.py`, which:

- renames 2.4 variables to 2.5+ names (for example `controller_users` becomes `aap_user_accounts`)
- moves source-only content to `excluded/` for review: the gateway services, routes, ports, settings and hub content
- drops what the new install already provides: the admin user, Red Hat EEs, installer credentials and system job schedules
- replaces `$encrypted$` secrets with `{{ vaulted_* }}` variables and writes an optional `secrets.yml` (see [Secrets](#secrets))
- wraps any Jinja in the data with `!unsafe`, so it is imported literally
- checks every variable against the installed `infra.aap_configuration`

```bash
mkdir -p migrations/acme
cp migrations/source.example.yml migrations/acme/source.yml     # old AAP URL and credentials

# 1. Export and normalize (don't pass extra_vars.yml here)
ansible-playbook export_aap.yml -e customer=acme -e @migrations/acme/source.yml

# 2. Read migrations/acme/report.txt
#    Optional: fill in migrations/acme/secrets.yml, then ansible-vault encrypt it

# 3. Deploy the new AAP and import the customer configuration
#    (add -e @migrations/acme/secrets.yml if you filled it in)
ansible-playbook platform.yml -e @extra_vars.yml \
  -e aap_configs_dir=$PWD/migrations/acme/configs
```

### Secrets

You don't have to supply secrets, so customers who don't want them in files, even
encrypted, can leave them out:

- Each secret not supplied is imported as the placeholder `__SET_IN_AAP__`. For
  `ssh_key_data`, a throwaway SSH key is generated for the run, because AAP only
  accepts a valid private key there. The key isn't authorized anywhere.
- Every object is still created and linked, so job templates, projects and
  inventory sources that use those credentials import normally.
- At the end, the run lists the credentials that got a placeholder. Set the real
  values in the AAP UI.
- Credentials are imported with `update_secrets: false`, so later runs keep the
  values set in AAP. To push the supplied values over what AAP holds (for example
  to rotate secrets from code), run with `-e aap_update_secrets=true`.
- To supply some or all secrets, uncomment them in `secrets.yml` and pass
  `-e @migrations/acme/secrets.yml`, or pass each one with `-e vaulted_<name>=<value>`.

Notification templates have no `update_secrets` option. Their secrets (SMTP
password, Slack token) are rewritten on every run, so a value typed in the UI
reverts to the placeholder. Supply those secrets, or set them in the UI after the
last run.

For a large AAP 2.4 source you can run it step by step with tags. Results build up in
`raw/`, and only the `export` phase connects to the source:

```bash
S="-e customer=acme -e @migrations/acme/source.yml"
ansible-playbook export_aap.yml $S -t organizations,credential_types,credentials,export
ansible-playbook export_aap.yml $S -t projects,inventory,export
ansible-playbook export_aap.yml -e customer=acme -t projects,format        # offline
ansible-playbook export_aap.yml -e customer=acme -t normalize              # rebuild configs/
# only some objects of a type:
ansible-playbook export_aap.yml $S -t job_templates,export \
  -e '{"export_filter": {"job_templates": ["Deploy App", "Patch Linux"]}}'
```

- Object tags: `organizations`, `users`, `teams`, `credential_types`, `credentials`,
  `credential_input_sources`, `notification_templates`, `execution_environments`, `projects`,
  `inventory` (inventories, hosts and groups), `inventory_sources`, `job_templates`,
  `workflow_job_templates`, `applications`, `schedules`.
- Phase tags: `export`, `format`, `normalize`.
- With no object tag, every type is processed. With no phase tag, every phase runs.
- `ansible-playbook export_aap.yml -e customer=x --list-tags` lists them all.
- `awx.awx.export` can't fetch `schedules` or `applications` on their own, so those two tags do one full export and keep only that part.
- By default (`export_skip_all_only: true`), a run with no object tag exports each type with
  its own call and never uses `all: true`, so it works on large controllers. Schedules and
  applications are skipped; export them on their own with `-t schedules,export` or
  `-t applications,export` when you need them. To include them in an untagged run, add
  `-e export_skip_all_only=false`:

  ```bash
  ansible-playbook export_aap.yml -e customer=acme -e @migrations/acme/source.yml \
    -e export_skip_all_only=false
  ```
- 2.5+ sources always export everything with `filetree_create`.

Each customer gets this layout under `migrations/<customer>/`, which git ignores:

| Path | Contents |
| --- | --- |
| `raw/` | Untouched export |
| `configs/` | Importable configuration |
| `excluded/` | Dropped variables, with the reason for each |
| `secrets.yml` | Optional values for the secrets |
| `report.txt` | What was imported, excluded or dropped |

Before deploying, `platform.yml` prints the configuration directory it will
import, and lists the `vaulted_*` secrets that weren't supplied. Those are imported as placeholders.

2.4 exports also need `awxkit` in the Python that Ansible runs on:
`$(head -1 $(which ansible-playbook) | cut -c3-) -m pip install awxkit`.

## Existing AAP: run from inside AAP

### Prerequisites

- Ansible Automation Platform (AAP) version 2.5 already installed.
- AAP credential configured (either with username/password or token).
- Access to create Projects and Job Templates within the platform.

## Getting Started

To begin using this repository with a fresh AAP 2.5 installation, follow these steps:

### 1. **Create a Credential**  
Set up an Ansible Automation Platform credential that will be used in your Job Template.

![Create Credential](docs/pictures/create-credential.png)

### 2. **Create a Project**  
Create a new AAP Project that points to this repository.

![Create Project](docs/pictures/create-project.png)

### 3. **Set Up an Inventory**  
Use a demo inventory or any inventory that includes `localhost` as the only host.

![Set Up Inventory](docs/pictures/setup-inventory.png)

### 4. **Create a Job Template**  
Create a Job Template using the credential, project, and inventory created above.  
Make sure to include an extra variable pointing to the `configs` directory in this repository.

```yaml
aap_configs_dir: /runner/project/configs/default   # or configs/<set>
```

![Create a Job Template](docs/pictures/create-job-template.png)
