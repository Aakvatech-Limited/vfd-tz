import frappe

POSTING_INFO_FIELD = "Sales Invoice-vfd_posting_info"
POSTING_INFO_DOCTYPE = "VFD Invoice Posting Info"


def restore_posting_info_link():
	"""Point Sales Invoice.vfd_posting_info back at the vfd_tz posting record.

	csf_tz ships the same field linked to VFD Provider Posting and applies it in its own
	after_migrate, which runs after fixtures are synced and so overwrites the vfd_tz fixture.
	Only the link target is restored: the csf_tz definitions of the other shared fields are kept.
	"""
	options = frappe.db.get_value("Custom Field", POSTING_INFO_FIELD, "options")
	if not options or options == POSTING_INFO_DOCTYPE:
		return

	field = frappe.get_doc("Custom Field", POSTING_INFO_FIELD)
	field.options = POSTING_INFO_DOCTYPE
	field.save(ignore_permissions=True)
