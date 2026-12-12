app_name = "abenext_connect"
app_title = "Abenext Connect"
app_publisher = "Abenext"
app_description = "Business integrations, documents and communication"
app_email = ""
app_license = "Private development; distribution terms pending owner approval"

# No ERPNext/sibling dependencies, global assets or Desk overrides.

# Scope the development configuration DocType even through generic Desk/REST APIs.
permission_query_conditions = {
    "Abenext Connect QB Configuration": "abenext_connect.finance.setup_permissions.query_conditions"
}
has_permission = {
    "Abenext Connect QB Configuration": "abenext_connect.finance.setup_permissions.has_permission"
}

# Default-disabled; central contract must allow recurring reads.
scheduler_events = {"cron": {"* * * * *": ["abenext_connect.intelligence.ocr_jobs.tick"], "*/5 * * * *": ["abenext_connect.sync.scheduler.tick", "abenext_connect.communications.email_schedule.tick", "abenext_connect.files.scheduled_export.tick"]}}

# V2 central guard. This is a staging branch; unported external RPCs remain
# denied by the allowlist and existing deny-only integration adapters.
before_request = ["abenext_connect.licensing_v2.guard.before_request"]
doc_events = {"*": {event: "abenext_connect.licensing_v2.guard.document_event"
                   for event in ("validate", "on_submit", "on_cancel", "on_trash")}}
after_install = "abenext_connect.licensing_v2.service.install"
scheduler_events["cron"]["*/15 * * * *"] = [
    "abenext_connect.licensing_v2.service.refresh_due",
    "abenext_connect.licensing_v2.usage.reconcile_tick",
]
