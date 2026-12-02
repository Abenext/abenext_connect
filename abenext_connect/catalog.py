"""Approved v1.1 capability identifiers; informational until licensed."""
PRODUCT = "abenext_connect"
MODULES = (
    ("C01", "finance", "Finance Sync"),
    ("C02", "documents", "Documents"),
    ("C03", "intelligence", "OCR Review"),
    ("C04", "files", "Files & ShareFile"),
    ("C05", "whatsapp", "WhatsApp"),
    ("C06", "mail", "Email"),
    ("C07", "chat", "Inbox"),
    ("C08", "voice", "Calls"),
    ("C09", "portal", "Clients"),
    ("C10", "automation", "Automation"),
    ("C11", "control_center", "Control Center"),
)


# These labels describe implemented workspace code, not runtime health,
# customer entitlement or a successful provider connection.
WORKSPACES = {
    "C01": ("Diagnostic workspace", "/connect-quickbooks", "QuickBooks setup, read-only capture and master review. Actual posting and two-way writes pending."),
    "C02": ("Review workspace", "/connect-document-review", "Private test originals and accounting review. Storage infrastructure must be verified."),
    "C03": ("Setup required", "/connect-document-review", "Bounded OCR and mapping suggestions. Isolated scanner and worker verification required; central AI pending."),
    "C04": ("Diagnostic workspace", "/connect-sharefile", "Authorized folder read and import; upload preparation. Automatic transfers require further verification and licensing."),
    "C05": ("Setup rehearsal", "/connect-communications", "Seven WhatsApp provider selections, signed Meta/Twilio receive preparation and configurable local bot; additional transport adapters and live delivery gated."),
    "C06": ("Setup rehearsal", "/connect-communications", "Mapped Frappe Email Account and prospective received-text scheduler; live intake remains gated."),
    "C07": ("Local test workspace", "/connect-communications", "Scoped communication history, provider text, attachments and local review. Live delivery remains gated."),
    "C08": ("Handoff preparation", "/connect-communications", "Consent-based local Engage handoff; actual call routing requires an approved cross-product contract."),
    "C09": ("License required", "/connect-client", "Customer sign-in and membership code exist. Commercial access and secure intake remain gated."),
    "C10": ("Setup and license required", "/connect-customers", "Read scheduler settings and run history. Automatic execution is gated."),
    "C11": ("Setup workspace", "/connect-customers", "Customer onboarding and company-specific readiness evidence. Production activation pending."),
}


def feature_catalog():
    return [
        {"code": code, "feature_id": "connect." + key, "title": title,
         "status": WORKSPACES[code][0], "route": WORKSPACES[code][1],
         "description": WORKSPACES[code][2], "enabled": False}
        for code, key, title in MODULES
    ]
