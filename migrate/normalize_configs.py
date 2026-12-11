#!/usr/bin/env python
"""Normalize an AAP export into a configs dir that infra.aap_configuration can import
into a fresh AAP 2.5 / 2.6 / 2.7.

Works on both:
  * 2.4 exports formatted by formatting.py
  * 2.5+ exports produced by infra.aap_configuration_extended.filetree_create

What it does:
  1. Renames legacy (<= 2.4) variable names to their 2.5+ equivalents.
  2. Moves files that describe the *old* environment (gateway topology, settings,
     hub when not wanted, unknown variables) to <excluded_dir> for manual review.
  3. Drops objects the new install already manages (admin user, Red Hat
     execution environments, installer credentials, system job schedules).
  4. Removes null / empty-string fields so module defaults apply.
  5. Replaces "$encrypted$" secrets with {{ vaulted_* }} variables that fall back
     to a placeholder when no value is supplied, sets update_secrets: false on
     credentials holding them (re-runs never overwrite a secret set in AAP), and
     wraps any other Jinja found in the data with !unsafe so it is imported literally.
  6. Writes an optional secrets template listing every {{ vaulted_* }} variable,
     commented out (values already filled in are preserved on re-runs).
  7. Validates every top-level variable against the dispatch role of the
     installed infra.aap_configuration and writes report.txt.

Usage:
  normalize_configs.py <in_dir> <out_dir> --excluded <dir> --secrets <file>
                       [--dispatch-defaults <path>] [--keep-hub] [--admin-user admin]
"""
import argparse
import os
import re
import shutil
import sys

import yaml

# ---------------------------------------------------------------- yaml !unsafe


class Unsafe(str):
    """A string that must be imported literally (rendered as !unsafe)."""


class Loader(yaml.SafeLoader):
    pass


class Dumper(yaml.SafeDumper):
    pass


Loader.add_constructor("!unsafe", lambda loader, node: Unsafe(loader.construct_scalar(node)))
Dumper.add_representer(
    Unsafe, lambda dumper, data: dumper.represent_scalar("!unsafe", str(data), style="'")
)


def _str_presenter(dumper, data):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


Dumper.add_representer(str, _str_presenter)

# ------------------------------------------------------------------ rules

RENAMES = {
    "controller_organizations": "aap_organizations",
    "controller_users": "aap_user_accounts",
    "controller_user_accounts": "aap_user_accounts",
    "controller_teams": "aap_teams",
    "controller_applications": "aap_applications",
    "controller_notification_templates": "controller_notifications",
    "controller_job_templates": "controller_templates",
    "controller_workflow_job_templates": "controller_workflows",
}

# Describe the source environment's own topology/settings; importing them into a
# new cluster can break it. Kept in excluded/ for review.
ENVIRONMENT_SPECIFIC = {
    "gateway_http_ports",
    "gateway_routes",
    "gateway_service_clusters",
    "gateway_service_keys",
    "gateway_service_nodes",
    "gateway_services",
    "gateway_settings",
    "controller_settings",
    "controller_instances",
}

TUNING_PREFIXES = (
    "controller_configuration_",
    "gateway_configuration_",
    "eda_configuration_",
    "hub_configuration_",
    "aap_configuration_",
)

MANAGED_CREDENTIALS = {
    "Default Execution Environment Registry Credential",
    "Automation Hub Container Registry",
    "Automation Hub Community Repository",
    "Automation Hub Published Repository",
    "Automation Hub RH Certified Repository",
    "Automation Hub Validated Repository",
    "Ansible Galaxy",
}

SYSTEM_JOB_TEMPLATES = {
    "Cleanup Job Details",
    "Cleanup Activity Stream",
    "Cleanup Expired Sessions",
    "Cleanup Expired OAuth 2 Tokens",
    "Cleanup Host Metrics",
    "Cleanup Job Schedule",
}

# also matches "registry.********.io" when an export was masked by no_log
REDHAT_EE = re.compile(r"^registry\.[^/]+\.io/ansible-automation-platform-")
MASKED = "********"

# Fallback if the installed collection's dispatch defaults can't be read.
FALLBACK_DISPATCH_VARS = {
    "aap_applications", "aap_organizations", "aap_teams", "aap_user_accounts",
    "controller_bulk_hosts", "controller_credential_input_sources",
    "controller_credential_types", "controller_credentials",
    "controller_execution_environments", "controller_groups", "controller_hosts",
    "controller_instance_groups", "controller_instances", "controller_inventories",
    "controller_inventory_sources", "controller_labels", "controller_launch_jobs",
    "controller_notifications", "controller_projects", "controller_roles",
    "controller_schedules", "controller_settings", "controller_templates",
    "controller_workflow_launch_jobs", "controller_workflows",
    "eda_controller_tokens", "eda_credential_input_sources", "eda_credential_types",
    "eda_credentials", "eda_decision_environments", "eda_event_streams",
    "eda_projects", "eda_rulebook_activations", "gateway_authenticator_maps",
    "gateway_authenticators", "gateway_http_ports", "gateway_role_definitions",
    "gateway_role_team_assignments", "gateway_role_user_assignments",
    "gateway_routes", "gateway_service_clusters", "gateway_service_keys",
    "gateway_service_nodes", "gateway_services", "gateway_settings",
    "hub_collection_list", "hub_collection_remotes", "hub_collection_repositories",
    "hub_collections", "hub_custom_collections", "hub_ee_images", "hub_ee_registries",
    "hub_ee_repositories", "hub_ee_repository_sync", "hub_namespaces",
}

VAULT_REF = re.compile(r"^\{\{\s*(vaulted_[A-Za-z0-9_]+)\s*(\|\s*default\(.*\)\s*)?\}\}$")
# Stored in AAP when no value is supplied; must match aap_secret_placeholder in
# configure_automation_controller.yml.
PLACEHOLDER = "__SET_IN_AAP__"
UPDATE_SECRETS = "{{ aap_update_secrets | default(false) }}"


# AAP rejects anything but a real private key in ssh_key_data, and a passphrase
# for an unencrypted key: fall back to a throwaway key generated at run time
# (configure_automation_controller.yml) and to no passphrase.
FIELD_FALLBACKS = {
    "ssh_key_data": 'aap_placeholder_ssh_key | default("' + PLACEHOLDER + '")',
    "ssh_key_unlock": '""',
}


def vault_ref(var, field=""):
    fallback = FIELD_FALLBACKS.get(field, '"' + PLACEHOLDER + '"')
    return "{{ " + var + " | default(" + fallback + ") }}"


JINJA = re.compile(r"\{\{|\{%|\{#")

# ---------------------------------------------------------------- helpers


def slug(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")


def load_dispatch_vars(path):
    if path and os.path.isfile(path):
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        names = {
            r["var"]
            for key, roles in data.items()
            if key.endswith("dispatcher_roles") and isinstance(roles, list)
            for r in roles
            if isinstance(r, dict) and "var" in r
        }
        if names:
            return names, path
    return FALLBACK_DISPATCH_VARS, "built-in list"


def object_label(item):
    if isinstance(item, dict):
        for key in ("name", "username", "input_field_name", "identifier"):
            if item.get(key):
                return item[key]
    return "item"


def clean(value):
    """Drop None / '' recursively (module defaults apply instead)."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if v is not None and v != ""}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def secure(value, prefix, refs, field=""):
    """Replace $encrypted$ with vaulted vars; mark other Jinja !unsafe; collect refs."""
    if isinstance(value, dict):
        return {k: secure(v, f"{prefix}_{slug(k)}", refs, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [secure(v, prefix, refs, field) for v in value]
    if isinstance(value, Unsafe):
        return value
    if isinstance(value, str):
        if value == "$encrypted$":
            var = f"vaulted_{prefix}"
            refs.add(var)
            return vault_ref(var, field)
        match = VAULT_REF.match(value.strip())
        if match:
            refs.add(match.group(1))
            return vault_ref(match.group(1), field)
        if JINJA.search(value):
            return Unsafe(value)
    return value


# ---------------------------------------------------------------- filters


def filter_objects(var, items, ctx):
    """Return (kept, dropped_labels)."""
    if not isinstance(items, list):
        return items, []
    kept, dropped = [], []
    for item in items:
        if not isinstance(item, dict):
            kept.append(item)
            continue
        name = object_label(item)
        if var == "aap_user_accounts" and item.get("username") == ctx["admin_user"]:
            dropped.append(f"{name} (installer-managed admin)")
            continue
        if var == "controller_execution_environments" and REDHAT_EE.match(str(item.get("image", ""))):
            dropped.append(f"{name} (Red Hat EE shipped with the new install)")
            continue
        if var == "controller_credentials" and item.get("name") in MANAGED_CREDENTIALS:
            dropped.append(f"{name} (installer-managed credential)")
            continue
        if var == "controller_schedules":
            ujt = item.get("unified_job_template")
            ujt = ujt.get("name") if isinstance(ujt, dict) else ujt
            if ujt in SYSTEM_JOB_TEMPLATES:
                dropped.append(f"{name} (system job schedule)")
                continue
        if var == "aap_user_accounts":
            # authenticator ids belong to the source environment
            item.pop("authenticators", None)
            item.pop("authenticator_uid", None)
        if var == "controller_projects" and item.get("scm_type"):
            item.pop("local_path", None)
        kept.append(item)
    return kept, dropped


def prune_references(data_by_file, dropped_creds):
    """Remove references to installer-managed credentials we dropped."""
    for data in data_by_file.values():
        for var in ("aap_organizations", "gateway_organizations"):
            for org in data.get(var, []) or []:
                if isinstance(org, dict) and isinstance(org.get("galaxy_credentials"), list):
                    org["galaxy_credentials"] = [
                        c for c in org["galaxy_credentials"] if c not in dropped_creds
                    ]


# ---------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("in_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--excluded", required=True)
    ap.add_argument("--secrets", required=True)
    ap.add_argument("--report")
    ap.add_argument("--dispatch-defaults")
    ap.add_argument("--keep-hub", action="store_true")
    ap.add_argument("--admin-user", default="admin")
    args = ap.parse_args()

    dispatch_vars, dispatch_src = load_dispatch_vars(args.dispatch_defaults)
    ctx = {"admin_user": args.admin_user}
    report = [f"Validated against: {dispatch_src}", ""]
    loaded, excluded, dropped_all = {}, {}, {}
    refs = set()

    for root, _, files in os.walk(args.in_dir):
        for fname in sorted(files):
            if not fname.endswith((".yml", ".yaml")):
                continue
            path = os.path.join(root, fname)
            rel = os.path.relpath(path, args.in_dir)
            with open(path) as f:
                data = yaml.load(f, Loader=Loader)
            if not isinstance(data, dict):
                continue

            keep, drop = {}, {}
            for var, value in data.items():
                var = RENAMES.get(var, var)
                if var.startswith(TUNING_PREFIXES):
                    keep[var] = value
                elif var in ENVIRONMENT_SPECIFIC:
                    drop[var] = ("source-environment specific", value)
                elif var.startswith("hub_") and not args.keep_hub:
                    drop[var] = ("hub content (use --keep-hub / migrate_include_hub)", value)
                elif var not in dispatch_vars:
                    drop[var] = ("not consumed by infra.aap_configuration.dispatch", value)
                elif value in (None, [], {}):
                    continue
                else:
                    keep[var] = value
            if keep:
                loaded[rel] = keep
            if drop:
                excluded[rel] = drop

    # object-level filtering
    dropped_creds = set()
    for rel, data in loaded.items():
        for var in list(data):
            kept, dropped = filter_objects(var, data[var], ctx)
            data[var] = kept
            if dropped:
                dropped_all.setdefault(var, []).extend(dropped)
                if var == "controller_credentials":
                    dropped_creds.update(d.split(" (")[0] for d in dropped)
    prune_references(loaded, dropped_creds)

    # clean + secure
    for rel, data in loaded.items():
        for var in list(data):
            value = clean(data[var])
            if isinstance(value, list):
                secured = []
                for item in value:
                    item_refs = set()
                    item = secure(item, f"{slug(var)}_{slug(object_label(item))}", item_refs)
                    refs.update(item_refs)
                    # keep secrets set in AAP by hand (or a previous run) on re-runs
                    if var == "controller_credentials" and item_refs and isinstance(item, dict):
                        item["update_secrets"] = UPDATE_SECRETS
                    secured.append(item)
                value = secured
            else:
                value = secure(value, slug(var), refs)
            data[var] = value

    # write outputs (out_dir is fully generated)
    if os.path.isdir(args.out_dir):
        shutil.rmtree(args.out_dir)
    if os.path.isdir(args.excluded):
        shutil.rmtree(args.excluded)
    counts = {}
    for rel, data in loaded.items():
        data = {k: v for k, v in data.items() if v not in ([], {}, None)}
        if not any(not k.startswith(TUNING_PREFIXES) for k in data):
            continue
        dest = os.path.join(args.out_dir, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "w") as f:
            f.write("---\n")
            yaml.dump(data, f, Dumper=Dumper, default_flow_style=False, sort_keys=False, width=1000)
        for var, value in data.items():
            if isinstance(value, list):
                counts[var] = counts.get(var, 0) + len(value)
    for rel, drop in excluded.items():
        dest = os.path.join(args.excluded, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "w") as f:
            f.write("---\n")
            for var, (reason, _) in drop.items():
                f.write(f"# {var}: excluded - {reason}\n")
            yaml.dump({k: v for k, (_, v) in drop.items()}, f, Dumper=Dumper,
                      default_flow_style=False, sort_keys=False, width=1000)

    # secrets template: keep existing values, add new keys
    existing = {}
    if os.path.isfile(args.secrets):
        with open(args.secrets) as f:
            existing = yaml.safe_load(f) or {}
    unset = ("CHANGEME", PLACEHOLDER, None, "")
    provided = {k: existing[k] for k in sorted(refs) if existing.get(k) not in unset}
    todo = [k for k in sorted(refs) if k not in provided]
    os.makedirs(os.path.dirname(os.path.abspath(args.secrets)), exist_ok=True)
    with open(args.secrets, "w") as f:
        f.write(
            "---\n"
            "# OPTIONAL. Secrets referenced by configs/ as {{ vaulted_* }}.\n"
            "# Without a value, the object is created with the placeholder " + PLACEHOLDER + "\n"
            "# and you set the real secret in AAP afterwards; later runs keep it\n"
            "# (update_secrets: false), unless run with -e aap_update_secrets=true.\n"
            "# To supply some here: uncomment, fill in, then\n"
            "#   ansible-vault encrypt " + os.path.basename(args.secrets) + "\n"
            "# They can also be passed one by one with -e vaulted_<name>=<value>.\n")
        if provided:
            yaml.dump(provided, f, Dumper=Dumper, default_flow_style=False, sort_keys=False)
        for k in todo:
            f.write(f"# {k}: CHANGEME\n")
    os.chmod(args.secrets, 0o600)

    # report
    report.append("Imported objects:")
    report += [f"  {var}: {n}" for var, n in sorted(counts.items())] or ["  (none)"]
    report += ["", "Excluded variables (see excluded/):"]
    report += [f"  {rel}: {var} - {reason}" for rel, d in sorted(excluded.items())
               for var, (reason, _) in d.items()] or ["  (none)"]
    report += ["", "Dropped objects:"]
    report += [f"  {var}: {d}" for var, ds in sorted(dropped_all.items()) for d in ds] or ["  (none)"]
    masked = []
    for root, _, files in os.walk(args.out_dir):
        for fname in files:
            with open(os.path.join(root, fname)) as f:
                masked += [f"  {fname}:{n}: {line.strip()[:100]}"
                           for n, line in enumerate(f, 1) if MASKED in line]
    if masked:
        report += ["", "WARNING - values masked with ******** by no_log during export (fix by hand):"]
        report += masked
    report += ["", f"Secrets not supplied ({len(todo)}) - imported as {PLACEHOLDER}, set them in AAP"
               f" afterwards or add them to {args.secrets} (optional):"]
    report += [f"  {k}" for k in todo] or ["  (none)"]
    text = "\n".join(report) + "\n"
    if args.report:
        with open(args.report, "w") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
