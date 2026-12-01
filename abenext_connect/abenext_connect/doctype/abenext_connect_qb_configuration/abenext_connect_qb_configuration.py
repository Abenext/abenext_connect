import frappe
from frappe.model.document import Document

from abenext_connect.api import foundation_access
from abenext_connect.finance.configuration import FIELDS, configuration_key, normalize


class AbenextConnectQBConfiguration(Document):
    def validate(self):
        if not foundation_access(frappe.session.user):
            frappe.throw("Administrator access required.", frappe.PermissionError)
        try:
            values = normalize({k: self.get(k) for k in FIELDS})
            self.update(values)
            self.configuration_key = configuration_key(values)
        except ValueError as exc:
            frappe.throw(str(exc), frappe.ValidationError)
