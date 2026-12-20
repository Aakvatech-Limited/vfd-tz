"""Permission-aware metrics for explicit TRA resend attempts, never fiscal sales."""

from datetime import datetime, time, timedelta

import frappe
from frappe import _
from frappe.utils import getdate

POSTING_INFO = "VFD Invoice Posting Info"
STATES = ("Accepted", "Rejected", "Unknown", "In Progress")
PAGE_SIZE = 200
DEFAULT_DAYS = 30
MAX_DAYS = 366


def normalize_filters(filters=None):
	frappe.only_for("System Manager")
	for doctype in (POSTING_INFO, "Sales Invoice"):
		if not frappe.has_permission(doctype, "read"):
			frappe.throw(_("Read permission is required for TRA resend analytics."), frappe.PermissionError)

	filters = (frappe.parse_json(filters) if isinstance(filters, str) else filters) or {}
	if not isinstance(filters, dict):
		frappe.throw(_("Invalid resend analytics filters."))
	today = getdate()
	try:
		to_date = getdate(filters.get("to_date") or today)
		from_date = getdate(filters.get("from_date") or (to_date - timedelta(days=DEFAULT_DAYS - 1)))
	except (ValueError, TypeError) as _error:
		frappe.throw(_("Enter valid dates."))
	if from_date > to_date or (to_date - from_date).days >= MAX_DAYS or to_date > today:
		frappe.throw(_("Choose a date range of up to 366 days ending today or earlier."))
	company = filters.get("company") or ""
	if not isinstance(company, str):
		frappe.throw(_("Invalid company."))
	if company and not frappe.has_permission("Company", "read", doc=company):
		frappe.throw(_("You cannot read this company."), frappe.PermissionError)
	state = filters.get("state") or ""
	if state not in (*STATES, "", "Uncertain"):
		frappe.throw(_("Invalid resend outcome."))
	return frappe._dict(from_date=from_date, to_date=to_date, company=company, state=state)


def get_attempts(filters=None):
	"""Get only audit attempts the current user can read, with readable linked invoices."""
	scope = normalize_filters(filters)
	start = datetime.combine(scope.from_date, time.min)
	end = datetime.combine(scope.to_date + timedelta(days=1), time.min)
	query_filters = [
		["resend_of", "is", "set"],
		["creation", ">=", start],
		["creation", "<", end],
	]

	# Use permission-aware get_list on both DocTypes, never get_all or raw SQL.
	# Check linked invoices again for custom document-level permission hooks.
	visible = []
	invoice_cache = {}
	offset = 0
	while True:
		page = frappe.get_list(
			POSTING_INFO,
			filters=query_filters,
			fields=["name", "sales_invoice", "creation", "rctnum", "resend_state", "ackcode", "resend_of"],
			order_by="creation asc, name asc",
			limit_start=offset,
			limit_page_length=PAGE_SIZE,
		)
		if not page:
			break
		names = sorted(
			{
				row.sales_invoice
				for row in page
				if row.sales_invoice and row.sales_invoice not in invoice_cache
			}
		)
		if names:
			invoice_filters = {"name": ["in", names]}
			if scope.company:
				invoice_filters["company"] = scope.company
			for name in names:
				invoice_cache[name] = None
			for invoice in frappe.get_list(
				"Sales Invoice",
				filters=invoice_filters,
				fields=["name", "company"],
				limit_page_length=len(names),
			):
				if frappe.has_permission("Sales Invoice", "read", doc=invoice.name):
					invoice_cache[invoice.name] = invoice.company
		for row in page:
			company = invoice_cache.get(row.sales_invoice)
			if company and frappe.has_permission(POSTING_INFO, "read", doc=row.name):
				row.company = company
				# An incomplete legacy audit record is an uncertain outcome, not a success.
				if row.resend_state not in STATES:
					row.resend_state = "Unknown"
				if (
					not scope.state
					or row.resend_state == scope.state
					or (scope.state == "Uncertain" and row.resend_state in ("Unknown", "In Progress"))
				):
					visible.append(row)
		offset += len(page)
		if len(page) < PAGE_SIZE:
			break
	return scope, visible


def summarize(attempts):
	counts = {state: 0 for state in STATES}
	for attempt in attempts:
		counts[attempt.resend_state] += 1
	return {
		"total": len(attempts),
		"accepted": counts["Accepted"],
		"rejected": counts["Rejected"],
		"uncertain": counts["Unknown"] + counts["In Progress"],
		"unique": len({attempt.sales_invoice for attempt in attempts}),
		"states": counts,
	}


def _card(metric, filters=None):
	scope = normalize_filters(filters)
	scope.state = ""
	scope, attempts = get_attempts(scope)
	summary = summarize(attempts)
	state = {"accepted": "Accepted", "rejected": "Rejected", "uncertain": "Uncertain"}.get(metric, "")
	return {
		"value": summary[metric],
		"route": ["query-report", "TRA Resend Audit"],
		"route_options": {
			"from_date": str(scope.from_date),
			"to_date": str(scope.to_date),
			"company": scope.company,
			"state": state,
		},
	}


@frappe.whitelist()
def total_attempts(filters=None):
	return _card("total", filters)


@frappe.whitelist()
def accepted_attempts(filters=None):
	return _card("accepted", filters)


@frappe.whitelist()
def rejected_attempts(filters=None):
	return _card("rejected", filters)


@frappe.whitelist()
def uncertain_attempts(filters=None):
	return _card("uncertain", filters)


@frappe.whitelist()
def unique_invoices(filters=None):
	return _card("unique", filters)


def outcome_chart(filters=None):
	_scope, attempts = get_attempts(filters)
	counts = summarize(attempts)["states"]
	return {
		"labels": list(STATES),
		"datasets": [{"name": _("Attempts"), "values": [counts[s] for s in STATES]}],
	}


def daily_chart(filters=None):
	scope, attempts = get_attempts(filters)
	days = [scope.from_date + timedelta(days=i) for i in range((scope.to_date - scope.from_date).days + 1)]
	buckets = {day: dict.fromkeys(STATES, 0) for day in days}
	for attempt in attempts:
		buckets[getdate(attempt.creation)][attempt.resend_state] += 1
	return {
		"labels": [str(day) for day in days],
		"datasets": [{"name": _(state), "values": [buckets[day][state] for day in days]} for state in STATES],
	}
