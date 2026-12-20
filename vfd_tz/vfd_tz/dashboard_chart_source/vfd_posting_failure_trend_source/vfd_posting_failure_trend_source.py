import frappe

from vfd_tz.vfd_tz.api.vfd_operations_analytics import failure_trend


@frappe.whitelist()
def get(chart_name=None, chart=None, no_cache=None, filters=None, **kwargs):
	return failure_trend(filters)
