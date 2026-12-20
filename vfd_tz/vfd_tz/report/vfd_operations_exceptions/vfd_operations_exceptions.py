import frappe
from frappe import _

from vfd_tz.vfd_tz.api.tra_resend_analytics import normalize_filters
from vfd_tz.vfd_tz.api.vfd_operations_analytics import METRICS, metric_rows


def execute(filters=None):
	scope = normalize_filters(filters)
	label = (filters or {}).get("metric") or METRICS["sales_pending"]
	metric = next((key for key, value in METRICS.items() if value == label), None)
	if not metric:
		frappe.throw(_("Unknown VFD operations metric."))
	columns = [
		{
			"fieldname": "document_type",
			"label": _("Type"),
			"fieldtype": "Link",
			"options": "DocType",
			"width": 180,
		},
		{
			"fieldname": "document",
			"label": _("Document"),
			"fieldtype": "Dynamic Link",
			"options": "document_type",
			"width": 180,
		},
		{
			"fieldname": "company",
			"label": _("Company"),
			"fieldtype": "Link",
			"options": "Company",
			"width": 180,
		},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 100},
		{"fieldname": "date", "label": _("Date"), "fieldtype": "Date", "width": 110},
		{"fieldname": "counter", "label": _("GC / Z / Receipt"), "fieldtype": "Data", "width": 125},
		{"fieldname": "ackcode", "label": _("ACK"), "fieldtype": "Data", "width": 85},
		{
			"fieldname": "parent_type",
			"label": _("Source Type"),
			"fieldtype": "Link",
			"options": "DocType",
			"width": 150,
		},
		{
			"fieldname": "parent",
			"label": _("Source Document"),
			"fieldtype": "Dynamic Link",
			"options": "parent_type",
			"width": 180,
		},
	]
	return columns, metric_rows(scope, metric)
