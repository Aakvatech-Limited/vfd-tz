"""Ensure the Sales Invoice posting reference has the correct Link target.

Existing installations may have a locally edited Custom Field. This patch
repairs the metadata in place, without touching invoice values or audit data.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	field_name = "Sales Invoice-vfd_posting_info"
	if not frappe.db.exists("DocType", "VFD Invoice Posting Info"):
		frappe.throw("VFD Invoice Posting Info DocType must exist before updating the Sales Invoice link")

	if not frappe.db.exists("Custom Field", field_name):
		create_custom_fields(
			{
				"Sales Invoice": [
					{
						"fieldname": "vfd_posting_info",
						"label": "VFD Posting Info",
						"insert_after": "vfd_time",
						"fieldtype": "Link",
						"options": "VFD Invoice Posting Info",
						"read_only": 1,
						"no_copy": 1,
						"allow_on_submit": 1,
					}
				]
			},
			update=True,
		)
		return

	custom_field = frappe.get_doc("Custom Field", field_name)
	if custom_field.fieldtype == "Link" and custom_field.options == "VFD Invoice Posting Info":
		return

	custom_field.fieldtype = "Link"
	custom_field.options = "VFD Invoice Posting Info"
	custom_field.save(ignore_permissions=True)
	frappe.clear_cache(doctype="Sales Invoice")
