import yaml

def parse_notification_templates(data):
    if not data:
        return []
    
    notif_list: list[str] = []
    for notif in data:
        notif_list.append(notif.get("name"))

    return notif_list

def parse_labels(data):
    if not data:
        return []
    
    label_list: list[str] = []
    for label in data:
        label_list.append(label.get("name"))

    return label_list

def parse_vars(variables):
    """Parse variables from string to dict if possible, else return as string."""
    if not variables or variables.strip() == "---":
        return {}
    try:
        return yaml.safe_load(variables)
    except Exception:
        return {"raw": variables}

def format_projects(data):
    formatted = {
        "controller_configuration_projects_async_retries": 60,
        "controller_configuration_projects_async_delay": 5,
        "controller_projects": []
    }
    for proj in data:
        formatted_proj = {
            "name": proj.get("name"),
            "scm_type": proj.get("scm_type"),
            "allow_override": proj.get("allow_override"),
            "credential": (proj.get("credential") or {}).get("name"),
            "default_environment": (proj.get("default_environment", "") or {}).get("name"),
            "notification_templates_started": parse_notification_templates((proj.get("related") or {}).get("notification_templates_started")),
            "notification_templates_success": parse_notification_templates((proj.get("related") or {}).get("notification_templates_success")),
            "notification_templates_error": parse_notification_templates((proj.get("related") or {}).get("notification_templates_error")),
            "scm_delete_on_update": proj.get("scm_delete_on_update"),
            "scm_refspec": proj.get("scm_refspec"),
            "scm_track_submodules": proj.get("scm_track_submodules"),
            "scm_update_cache_timeout": proj.get("scm_update_cache_timeout"),
            "scm_branch": proj.get("scm_branch"),
            "scm_clean": proj.get("scm_clean"),
            "description": proj.get("description", ""),
            "local_path": proj.get("local_path"),
            "organization": (proj.get("organization") or {}).get("name", "Default"),
            "scm_update_on_launch": proj.get("scm_update_on_launch"),
            "signature_validation_credential": proj.get("signature_validation_credential"),
            "timeout": proj.get("timeout"),
            "scm_url": proj.get("scm_url")
        }
        if proj.get("name") == "Demo Project":
            formatted_proj["state"] = "absent"
        formatted["controller_projects"].append(formatted_proj)
    return formatted

def format_inventories(data):
    inventories = []
    for inv in data:
        inventories.append({
            "name": inv.get("name"),
            "copy_from": inv.get("copy_from") if "copy_from" in inv else None,
            "description": inv.get("description", ""),
            "kind": inv.get("kind"),
            "host_filter": inv.get("host_filter", ""),
            "instance_groups": inv.get("instance_groups", []),
            "prevent_instance_group_fallback": inv.get("prevent_instance_group_fallback"),
            "variables": parse_vars(inv.get("variables", {})),
            "organization": (inv.get("organization") or {}).get("name", "Default")
        })
    return {"controller_inventories": inventories}

def format_credentials(data):
    credentials = []
    for cred in data:
        cred_type = (cred.get("credential_type") or {}).get("name", "")
        org = cred.get("organization") or {}
        cred_obj = {
            "name": cred.get("name", cred_type),
            "copy_from": cred.get("copy_from") if "copy_from" in cred else None,
            "description": cred.get("description", "created by Ansible"),
            "organization": org.get("name", "Default"),
            "credential_type": cred_type,
            "inputs": cred.get("inputs", {})
        }
        credentials.append(cred_obj)
    return {"controller_credentials": credentials}

def format_credentials_input_sources(data):
    """Accepts awx export format (names) or raw /api/v2/credential_input_sources/ results (ids + summary_fields)."""
    def cred_name(src, key):
        value = src.get(key)
        if isinstance(value, dict):
            return value.get("name")
        return ((src.get("summary_fields") or {}).get(key) or {}).get("name", value)

    cred_srcs = []
    for cred_src in data:
        cred_srcs.append({
            "input_field_name": cred_src.get("input_field_name"),
            "source_credential": cred_name(cred_src, "source_credential"),
            "target_credential": cred_name(cred_src, "target_credential"),
            "description": cred_src.get("description"),
            "metadata": cred_src.get("metadata")
        })
    return {"controller_credential_input_sources": cred_srcs}

def format_schedules(data):
    schedules = []
    for sched in data:
        sched_obj = {
            "name": sched.get("name"),
            "description": sched.get("description", ""),
            "rrule": sched.get("rrule"),
            "extra_data": sched.get("extra_data") if "extra_data" in sched else None,
            "inventory": (sched.get("inventory", {}) or {}).get("name") if isinstance(sched.get("inventory"), dict) else sched.get("inventory"),
            "credentials": [],
            "scm_branch": sched.get("scm_branch") if "scm_branch" in sched else None,
            "execution_environment": ((sched.get("execution_environment") or {}).get("name")
                                      if isinstance(sched.get("execution_environment"), dict)
                                      else sched.get("execution_environment")),
            "forks": sched.get("forks") if "forks" in sched else None,
            "instance_groups": sched.get("instance_groups", []),
            "job_slice_count": sched.get("job_slice_count") if "job_slice_count" in sched else None,
            "labels": None,
            "timeout": sched.get("timeout") if "timeout" in sched else None,
            "job_type": sched.get("job_type") if "job_type" in sched else None,
            "job_tags": sched.get("job_tags") if "job_tags" in sched else None,
            "skip_tags": sched.get("skip_tags") if "skip_tags" in sched else None,
            "limit": sched.get("limit") if "limit" in sched else None,
            "diff_mode": sched.get("diff_mode") if "diff_mode" in sched else None,
            "verbosity": sched.get("verbosity") if "verbosity" in sched else None,
            "organization": (sched.get("organization", {}) or {}).get("name") if isinstance(sched.get("organization"), dict) else sched.get("organization"),
            "unified_job_template": (sched.get("unified_job_template", {}) or {}).get("name"),
            "enabled": sched.get("enabled") if "enabled" in sched else None,
        }

        creds = sched.get("related", {}).get("credentials", [])
        sched_obj["credentials"] = [c.get("name") for c in creds if c.get("name")]

        schedules.append(sched_obj)
    return {"controller_schedules": schedules}

def format_job_templates(data):
    print("This function is not complet right now, so used with caution")

    templates_list = []
    for jt in data:
        jt_obj = {
            "name": jt.get("name"),
            "copy_from": jt.get("copy_from") if "copy_from" in jt else None,
            "description": jt.get("description", ""),
            "execution_environment": (jt.get("execution_environment", {}) or {}).get("name") if isinstance(jt.get("execution_environment"), dict) else jt.get("execution_environment"),
            "custom_virtualenv": jt.get("custom_virtualenv") if "custom_virtualenv" in jt else None,
            "job_type": jt.get("job_type", "run"),
            "inventory": (jt.get("inventory", {}) or {}).get("name") if isinstance(jt.get("inventory"), dict) else jt.get("inventory"),
            "organization": ((jt.get("natural_key") or {}).get("organization") or {}).get("name"),
            "project": (jt.get("project", {}) or {}).get("name") if isinstance(jt.get("project"), dict) else jt.get("project"),
            "playbook": jt.get("playbook"),
            "forks": jt.get("forks") if "forks" in jt else None,
            "limit": jt.get("limit") if "limit" in jt else None,
            "verbosity": jt.get("verbosity", 0) if ("verbosity" in jt or True) else None,
            "extra_vars": parse_vars(jt.get("extra_vars")) if isinstance(jt.get("extra_vars"), str) else jt.get("extra_vars", None),
            "job_tags": jt.get("job_tags") if "job_tags" in jt else None,
            "force_handlers": bool(jt.get("force_handlers") if "force_handlers" in jt else None),
            "skip_tags": jt.get("skip_tags") if "skip_tags" in jt else None,
            "start_at_task": jt.get("start_at_task") if "start_at_task" in jt else None,
            "diff_mode": bool(jt.get("diff_mode") if "diff_mode" in jt else None),
            "use_fact_cache": bool(jt.get("use_fact_cache") if "use_fact_cache" in jt else None),
            "host_config_key": jt.get("host_config_key") if "host_config_key" in jt else None,
            "ask_scm_branch_on_launch": bool(jt.get("ask_scm_branch_on_launch") if "ask_scm_branch_on_launch" in jt else None),
            "ask_diff_mode_on_launch": bool(jt.get("ask_diff_mode_on_launch") if "ask_diff_mode_on_launch" in jt else None),
            "ask_variables_on_launch": bool(jt.get("ask_variables_on_launch") if "ask_variables_on_launch" in jt else None),
            "ask_limit_on_launch": bool(jt.get("ask_limit_on_launch") if "ask_limit_on_launch" in jt else None),
            "ask_tags_on_launch": bool(jt.get("ask_tags") if "ask_tags" in jt or "ask_tags_on_launch" in jt else None),
            "ask_skip_tags_on_launch": bool(jt.get("ask_skip_tags") if "ask_skip_tags" in jt or "ask_skip_tags_on_launch" in jt else None),
            "ask_job_type_on_launch": bool(jt.get("ask_job_type_on_launch") if "ask_job_type_on_launch" in jt else None),
            "ask_verbosity_on_launch": bool(jt.get("ask_verbosity_on_launch") if "ask_verbosity_on_launch" in jt else None),
            "ask_inventory_on_launch": bool(jt.get("ask_inventory_on_launch") if "ask_inventory_on_launch" in jt else None),
            "ask_credential_on_launch": bool(jt.get("ask_credential_on_launch") if "ask_credential_on_launch" in jt else None),
            "ask_execution_environment_on_launch": bool(jt.get("ask_execution_environment_on_launch") if "ask_execution_environment_on_launch" in jt else None),
            "ask_forks_on_launch": bool(jt.get("ask_forks_on_launch") if "ask_forks_on_launch" in jt else None),
            "ask_instance_groups_on_launch": bool(jt.get("ask_instance_groups_on_launch") if "ask_instance_groups_on_launch" in jt else None),
            "ask_job_slice_count_on_launch": bool(jt.get("ask_job_slice_count_on_launch") if "ask_job_slice_count_on_launch" in jt else None),
            "ask_labels_on_launch": bool(jt.get("ask_labels_on_launch") if "ask_labels_on_launch" in jt else None),
            "ask_timeout_on_launch": bool(jt.get("ask_timeout_on_launch") if "ask_timeout_on_launch" in jt else None),
            "prevent_instance_group_fallback": bool(jt.get("prevent_instance_group_fallback") if "prevent_instance_group_fallback" in jt else None),
            "survey_enabled": bool(jt.get("survey_enabled") if "survey_enabled" in jt else None),
            "become_enabled": bool(jt.get("become_enabled") if "become_enabled" in jt else None),
            "allow_simultaneous": bool(jt.get("allow_simultaneous") if "allow_simultaneous" in jt else None),
            "timeout": jt.get("timeout") if "timeout" in jt else None,
            "instance_groups": jt.get("instance_groups", []),
            "job_slice_count": jt.get("job_slice_count") if "job_slice_count" in jt else None,
            "webhook_service": jt.get("webhook_service") if "webhook_service" in jt else None,
            "webhook_credential": (jt.get("webhook_credential", {}) or {}).get("name") if isinstance(jt.get("webhook_credential"), dict) else jt.get("webhook_credential"),
            "scm_branch": jt.get("scm_branch") if "scm_branch" in jt else None,
            "labels": parse_labels((jt.get("related") or {}).get("labels")),
            "state": jt.get("state") if "state" in jt else "present",
            "notification_templates_started": parse_notification_templates((jt.get("related") or {}).get("notification_templates_started")),
            "notification_templates_success": parse_notification_templates((jt.get("related") or {}).get("notification_templates_success")),
            "notification_templates_error": parse_notification_templates((jt.get("related") or {}).get("notification_templates_error")),
            "survey_spec": (jt.get("related") or {}).get("survey_spec") or jt.get("survey_spec") or jt.get("survey") or {}
        }

        # credentials: prefer direct field, fallback to related.credentials, return only names
        creds = (jt.get("related") or {}).get("credentials", [])
        jt_obj["credentials"] = [c.get("name") for c in creds if c.get("name")]

        templates_list.append(jt_obj)
    return {"controller_templates": templates_list}

def format_workflow_job_templates(data):
    """Format workflow job templates from AAP export to controller configuration format."""
    workflows = []
    
    for wf in data:
        # Get organization name - handle None case
        org_dict = wf.get("natural_key", {}).get("organization")
        org_name = org_dict.get("name") if org_dict else "Default"
        
        # Base workflow object with all required fields
        wf_obj = {
            "name": wf.get("name"),
            "description": wf.get("description", ""),
            "extra_vars": parse_vars(wf.get("extra_vars")) if isinstance(wf.get("extra_vars"), str) else (wf.get("extra_vars") or {}),
            "survey_enabled": wf.get("survey_enabled", False),
            "allow_simultaneous": wf.get("allow_simultaneous", False),
            "ask_variables_on_launch": wf.get("ask_variables_on_launch", False),
            "ask_inventory_on_launch": wf.get("ask_inventory_on_launch", False),
            "ask_scm_branch_on_launch": wf.get("ask_scm_branch_on_launch", False),
            "ask_limit_on_launch": wf.get("ask_limit_on_launch", False),
            "ask_labels_on_launch": wf.get("ask_labels_on_launch", False),
            "ask_skip_tags_on_launch": wf.get("ask_skip_tags_on_launch", False),
            "ask_tags_on_launch": wf.get("ask_tags_on_launch", False),
            "inventory": (wf.get("inventory", {}) or {}).get("name") if isinstance(wf.get("inventory"), dict) else wf.get("inventory"),
            "limit": wf.get("limit"),
            "scm_branch": wf.get("scm_branch"),
            "job_tags": wf.get("job_tags").split(",") if wf.get("job_tags") else [],
            "skip_tags": wf.get("skip_tags").split(",") if wf.get("skip_tags") else [],
            "organization": org_name,
            "state": "present",
            "labels": parse_labels((wf.get("related") or {}).get("labels")),
            "notification_templates_started": parse_notification_templates((wf.get("related") or {}).get("notification_templates_started")),
            "notification_templates_success": parse_notification_templates((wf.get("related") or {}).get("notification_templates_success")),
            "notification_templates_error": parse_notification_templates((wf.get("related") or {}).get("notification_templates_error")),
            "notification_templates_approvals": parse_notification_templates((wf.get("related") or {}).get("notification_templates_approvals")),
            "survey_spec": (wf.get("related") or {}).get("survey_spec", {}),
        }
        
        # Handle schedules - extract just names
        schedules = (wf.get("related") or {}).get("schedules", [])
        wf_obj["schedules"] = [s.get("name") for s in schedules if isinstance(s, dict) and s.get("name")] if schedules else []
        
        # Process workflow nodes to simplified format
        workflow_nodes = (wf.get("related") or {}).get("workflow_nodes", [])
        simplified_nodes = []
        
        for node in workflow_nodes:
            simplified_node = {
                "identifier": node.get("identifier"),
                "all_parents_must_converge": node.get("all_parents_must_converge", False),
            }
            
            # Get unified_job_template name
            unified_jt = node.get("unified_job_template")
            if unified_jt and isinstance(unified_jt, dict):
                simplified_node["unified_job_template"] = unified_jt.get("name")
            
            # Handle approval template (no unified_job_template for approval nodes)
            approval_template = (node.get("related") or {}).get("create_approval_template")
            if approval_template:
                simplified_node["approval_node"] = {
                    "name": approval_template.get("name"),
                    "description": approval_template.get("description", ""),
                    "timeout": approval_template.get("timeout", 0)
                }
            
            # Optional node-level overrides - only add if present
            node_related = node.get("related", {})
            
            # Credentials
            node_creds = node_related.get("credentials", [])
            if node_creds:
                simplified_node["credentials"] = [c.get("name") for c in node_creds if c.get("name")]
            
            # Instance groups
            if node.get("instance_groups"):
                simplified_node["instance_groups"] = node.get("instance_groups")
            
            # Node-level labels
            node_labels = node_related.get("labels", [])
            if node_labels:
                simplified_node["labels"] = parse_labels(node_labels)
            
            # Node-level settings - only include if not None/empty
            if node.get("limit"):
                simplified_node["limit"] = node.get("limit")
            if node.get("scm_branch"):
                simplified_node["scm_branch"] = node.get("scm_branch")
            if node.get("diff_mode") is not None:
                simplified_node["diff_mode"] = node.get("diff_mode")
            if node.get("job_type"):
                simplified_node["job_type"] = node.get("job_type")
            if node.get("job_tags"):
                simplified_node["job_tags"] = node.get("job_tags").split(",") if isinstance(node.get("job_tags"), str) else node.get("job_tags")
            if node.get("skip_tags"):
                simplified_node["skip_tags"] = node.get("skip_tags").split(",") if isinstance(node.get("skip_tags"), str) else node.get("skip_tags")
            if node.get("verbosity") is not None:
                simplified_node["verbosity"] = node.get("verbosity")
            if node.get("timeout"):
                simplified_node["timeout"] = node.get("timeout")
            if node.get("extra_data"):
                simplified_node["extra_data"] = node.get("extra_data")
            if node.get("inventory"):
                simplified_node["inventory"] = (node.get("inventory") or {}).get("name") if isinstance(node.get("inventory"), dict) else node.get("inventory")
            if node.get("execution_environment"):
                simplified_node["execution_environment"] = (node.get("execution_environment") or {}).get("name") if isinstance(node.get("execution_environment"), dict) else node.get("execution_environment")
            if node.get("forks"):
                simplified_node["forks"] = node.get("forks")
            if node.get("job_slice_count"):
                simplified_node["job_slice_count"] = node.get("job_slice_count")
            
            # Extract success/failure/always node identifiers
            success_nodes = node_related.get("success_nodes", [])
            if success_nodes:
                simplified_node["success_nodes"] = [n.get("identifier") for n in success_nodes if n.get("identifier")]
            
            failure_nodes = node_related.get("failure_nodes", [])
            if failure_nodes:
                simplified_node["failure_nodes"] = [n.get("identifier") for n in failure_nodes if n.get("identifier")]
            
            always_nodes = node_related.get("always_nodes", [])
            if always_nodes:
                simplified_node["always_nodes"] = [n.get("identifier") for n in always_nodes if n.get("identifier")]
            
            simplified_nodes.append(simplified_node)
        
        wf_obj["simplified_workflow_nodes"] = simplified_nodes
        workflows.append(wf_obj)
    
    return {"controller_workflows": workflows}

def format_credential_types(data):
    credential_types = []
    for cred_type in data:
        cred_type_obj = {
            "name": cred_type.get("name"),
            "description": cred_type.get("description"),
            "kind": cred_type.get("kind"),
            "inputs": cred_type.get("inputs", {}),
            "injectors": cred_type.get("injectors", {})
        }
        credential_types.append(cred_type_obj)
    return {"controller_credential_types": credential_types}

def format_notifications(data):
    notifications = []
    for notif in data:
        notif_obj = {
            "name": notif.get("name"),
            "copy_from": notif.get("copy_from") if "copy_from" in notif else None,
            "description": notif.get("description"),
            "organization": (notif.get("organization") or {}).get("name", "Default"),
            "notification_type": notif.get("notification_type"),
            "notification_configuration": notif.get("notification_configuration", {}),
            "messages": notif.get("messages", {})
        }
        notifications.append(notif_obj)
    return {"controller_notifications": notifications}

def format_teams(data):
    teams = []
    for team in data:
        team_obj = {
            "name": team.get("name"),
            "organization": (team.get("organization") or {}).get("name", "Default")
        }
        teams.append(team_obj)
    return {"aap_teams": teams}

def format_applications(data):
    applications = []
    for app in data:
        app_obj = {
            "name": app.get("name"),
            "description": app.get("description"),
            "organization": (app.get("organization") or {}).get("name", "Default"),
            "authorization_grant_type": app.get("authorization_grant_type"),
            "client_type": app.get("client_type"),
            "redirect_uris": app.get("redirect_uris", {}),
            "skip_authorization": app.get("skip_authorization")
        }
        applications.append(app_obj)
    return {"aap_applications": applications}

def format_execution_environments(data):
    ee_list = []
    for ee in data:
        ee_obj = {
            "name": ee.get("name"),
            "description": ee.get("description"),
            "image": ee.get("image"),
            "pull": ee.get("pull") or "always",
            "credential": (ee.get("credential") or {}).get("name"),
            "organization": (ee.get("organization") or {}).get("name"),
        }
        ee_list.append(ee_obj)
    return {"controller_execution_environments": ee_list}

def format_inventory_sources(data):
    formatted = {
        "controller_configuration_inventory_source_update_async_retries": 60,
        "controller_configuration_inventory_source_update_async_delay": 2,
        "controller_inventory_sources": []
    }
    for src in data:
        src_obj = {
            "name": src.get("name"),
            "description": src.get("description"),
            "source": src.get("source"),
            "source_path": src.get("source_path", ""),
            "source_vars": parse_vars(src.get("source_vars", {})),
            "enabled_var": src.get("enabled_var", ""),
            "enabled_value": src.get("enabled_value", ""),
            "host_filter": src.get("host_filter", ""),
            "limit": src.get("limit", ""),
            "execution_environment": (src.get("execution_environment", "") or {}).get("name"),
            "overwrite_vars": src.get("overwrite_vars", ""),
            "custom_virtualenv": src.get("custom_virtualenv", ""),
            "timeout": src.get("timeout", ""),
            "verbosity": src.get("verbosity", ""),
            "scm_branch": src.get("scm_branch", ""),
            "source_project": (src.get("source_project") or {}).get("name"),
            "inventory": (src.get("inventory") or {}).get("name"),
            "organization": ((src.get("inventory") or {}).get("organization") or {}).get("name"),
            "credential": (src.get("credential", "") or {}).get("name"),
            "overwrite": src.get("overwrite", True),
            "update_on_launch": src.get("update_on_launch", True),
            "update_cache_timeout": src.get("update_cache_timeout", 0),
            "wait": src.get("wait", True),
            "notification_templates_started": parse_notification_templates((src.get("related") or {}).get("notification_templates_started")),
            "notification_templates_success": parse_notification_templates((src.get("related") or {}).get("notification_templates_success")),
            "notification_templates_error": parse_notification_templates((src.get("related") or {}).get("notification_templates_error"))
        }

        formatted["controller_inventory_sources"].append(src_obj)
    return formatted

def format_organizations(data):
    orgs = []
    for org in data:
        org_obj = {
            "name": org.get("name"),
            "description": org.get("description", ""),
            "custom_virtualenv": org.get("custom_virtualenv", ""),
            "max_hosts": org.get("max_hosts", ""),
            "instance_groups": org.get("instance_groups", []),
            "default_environment": (org.get("default_environment", "") or {}).get("name"),
            "galaxy_credentials": [],
            "notification_templates_started": parse_notification_templates((org.get("related") or {}).get("notification_templates_started")),
            "notification_templates_success": parse_notification_templates((org.get("related") or {}).get("notification_templates_success")),
            "notification_templates_error": parse_notification_templates((org.get("related") or {}).get("notification_templates_error")),
            "notification_templates_approvals": parse_notification_templates((org.get("related") or {}).get("notification_templates_approvals"))
        }
        # Parse static credentials from export
        creds = (org.get("related") or {}).get("galaxy_credentials", [])
        org_obj["galaxy_credentials"] = [c.get("name") for c in creds if c.get("name")]

        orgs.append(org_obj)
    return {"aap_organizations": orgs}

def format_users(data):
    users = []

    for user in data:
        if user.get("username") == "admin":
            continue
        
        user_obj = {
            "username": user.get("username"),
            "password": user.get("password"),
            "email": user.get("email"),
            "first_name": user.get("first_name"),
            "last_name": user.get("last_name"),
            "is_superuser": user.get("is_superuser"),
            "is_system_auditor": user.get("is_system_auditor")
        }

        users.append(user_obj)
    return {"aap_user_accounts": users}

def format_hosts(data):
    hosts_list = []
    for inv in data:
        inventory_name = inv.get("name")
        related = inv.get("related", {})
        hosts = related.get("hosts", [])
        for host in hosts:
            host_name = host.get("name")
            # Parse variables if present
            vars_dict = parse_vars(host.get("variables", ""))
            hosts_list.append({
                "name": host_name,
                "description": host.get("description"),
                "inventory": inventory_name,
                "enabled": host.get("enabled"),
                "variables": vars_dict
            })
    return {"controller_hosts": hosts_list}

def format_groups(data):
    groups_list = []
    for inv in data:
        inventory_name = inv.get("name")
        related = inv.get("related", {})
        groups = related.get("groups", [])
        for group in groups:
            group_name = group.get("name")
            # Parse variables if present
            vars_dict = parse_vars(group.get("variables", ""))
            group_obj = {
                "name": group_name,
                "description": group.get("description"),
                "inventory": inventory_name,
                "variables": vars_dict
            }
            # Add hosts if present
            hosts = group.get("related", {}).get("hosts", [])
            if hosts:
                group_obj["hosts"] = [h.get("name") for h in hosts]
            # Add children if present
            children = group.get("related", {}).get("children", [])
            if children:
                group_obj["children"] = [c.get("name") for c in children]
            groups_list.append(group_obj)
    return {"controller_groups": groups_list}