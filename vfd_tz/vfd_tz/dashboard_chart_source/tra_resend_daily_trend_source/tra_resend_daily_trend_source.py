import frappe

from vfd_tz.vfd_tz.api.tra_resend_analytics import daily_chart


@frappe.whitelist()
def get(chart_name=None, chart=None, no_cache=None, filters=None, **kwargs):
	return daily_chart(filters)
