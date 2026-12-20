import frappe

from vfd_tz.vfd_tz.api.vfd_operations_analytics import queue_chart


@frappe.whitelist()
def get(chart_name=None, chart=None, no_cache=None, filters=None, **kwargs):
	return queue_chart(filters)
