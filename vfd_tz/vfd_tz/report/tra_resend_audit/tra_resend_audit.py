from frappe import _

from vfd_tz.vfd_tz.api.tra_resend_analytics import get_attempts, summarize


def execute(filters=None):
	_scope, attempts = get_attempts(filters)
	columns = [
		{
			"fieldname": "name",
			"label": _("Attempt"),
			"fieldtype": "Link",
			"options": "VFD Invoice Posting Info",
			"width": 175,
		},
		{
			"fieldname": "sales_invoice",
			"label": _("Invoice"),
			"fieldtype": "Link",
			"options": "Sales Invoice",
			"width": 175,
		},
		{
			"fieldname": "company",
			"label": _("Company"),
			"fieldtype": "Link",
			"options": "Company",
			"width": 170,
		},
		{"fieldname": "creation", "label": _("Attempt Time"), "fieldtype": "Datetime", "width": 170},
		{"fieldname": "resend_state", "label": _("Outcome"), "fieldtype": "Data", "width": 115},
		{"fieldname": "rctnum", "label": _("Receipt Number"), "fieldtype": "Data", "width": 120},
		{"fieldname": "ackcode", "label": _("ACK"), "fieldtype": "Data", "width": 80},
		{
			"fieldname": "resend_of",
			"label": _("Original Acknowledgement"),
			"fieldtype": "Link",
			"options": "VFD Invoice Posting Info",
			"width": 190,
		},
	]
	counts = summarize(attempts)
	summary = [
		{"value": counts["total"], "label": _("Attempts"), "datatype": "Int"},
		{"value": counts["unique"], "label": _("Unique Invoices"), "datatype": "Int"},
	]
	return columns, attempts, None, None, summary
