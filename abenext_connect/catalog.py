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


def feature_catalog():
    return [
        {"code": code, "feature_id": "connect." + key, "title": title,
         "status": "In development" if code == "C11" else "Coming soon",
         "enabled": False}
        for code, key, title in MODULES
    ]
