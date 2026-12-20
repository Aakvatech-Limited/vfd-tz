"""Current VFD exception queues and recorded posting failures by acknowledgement date."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import getdate

from vfd_tz.vfd_tz.api.tra_resend_analytics import normalize_filters

SALES = "Sales Invoice"
TAX = "VFD Tax Invoice"
Z_REPORT = "VFD Z Report"
REGISTRATION = "VFD Registration"
INVOICE_POSTING = "VFD Invoice Posting Info"
Z_POSTING = "VFD Z Report Posting Info"

METRICS = {
	"sales_pending": "Sales Invoices Pending",
	"sales_failed": "Sales Invoices Failed",
	"tax_pending": "VFD Tax Invoices Pending",
	"tax_failed": "VFD Tax Invoices Failed",
	"z_pending": "Z Reports Pending",
	"z_failed": "Z Reports Failed",
	"invoice_failures": "Invoice Posting Failures (30d)",
	"z_failures": "Z Report Posting Failures (30d)",
}


def _require(*doctypes):
	for doctype in doctypes:
		if not frappe.has_permission(doctype, "read"):
			frappe.throw(_("Read permission is required for {0}.").format(doctype), frappe.PermissionError)


def _pages(doctype, filters, fields):
	_require(doctype)
	offset = 0
	while True:
		rows = frappe.get_list(
			doctype,
			filters=filters,
			fields=fields,
			order_by="name asc",
			limit_start=offset,
			limit_page_length=200,
		)
		if not rows:
			break
		yield from rows
		offset += len(rows)
		if len(rows) < 200:
			break


def _readable(doctype, names, fields, extra=None):
	names = sorted({name for name in names if name})
	result = {}
	for i in range(0, len(names), 200):
		batch = names[i : i + 200]
		filters = {"name": ["in", batch], **(extra or {})}
		for row in _pages(doctype, filters, ["name", *fields]):
			if frappe.has_permission(doctype, "read", doc=row.name):
				result[row.name] = row
	return result


def _company_filter(scope):
	return {"company": scope.company} if scope.company else {}


def _z_companies(z_rows, scope):
	registrations = _readable(
		REGISTRATION, [row.vfd_registration for row in z_rows], ["company"], _company_filter(scope)
	)
	return {
		row.name: registrations[row.vfd_registration].company
		for row in z_rows
		if row.vfd_registration in registrations
	}


def _detail(doctype, name, company, status, date, **extra):
	return {
		"document_type": doctype,
		"document": name,
		"company": company,
		"status": status,
		"date": date,
		**extra,
	}


def queue_rows(scope, metric):
	if metric.startswith(("sales_", "tax_")):
		doctype = SALES if metric.startswith("sales_") else TAX
		status = "Pending" if metric.endswith("_pending") else "Failed"
		filters = {
			"docstatus": 1,
			"is_return": 0,
			"vfd_posting_info": "",
			"vfd_status": status,
			**_company_filter(scope),
		}
		return [
			_detail(doctype, row.name, row.company, row.vfd_status, row.vfd_date, counter=row.vfd_gc)
			for row in _pages(doctype, filters, ["name", "company", "vfd_status", "vfd_date", "vfd_gc"])
			if frappe.has_permission(doctype, "read", doc=row.name)
		]

	if metric in ("z_pending", "z_failed"):
		rows = [
			row
			for row in _pages(
				Z_REPORT,
				{"docstatus": 1, "sent_status": ["!=", "Success"]},
				["name", "vfd_registration", "date", "sent_status", "znumber"],
			)
			if frappe.has_permission(Z_REPORT, "read", doc=row.name)
			and (row.sent_status == "Failed") == (metric == "z_failed")
		]
		companies = _z_companies(rows, scope)
		return [
			_detail(
				Z_REPORT,
				row.name,
				companies[row.name],
				row.sent_status or "Not Sent",
				row.date,
				counter=row.znumber,
			)
			for row in rows
			if row.name in companies
		]
	frappe.throw(_("Unknown queue metric."))


def failure_rows(scope, metric):
	# Date is the recorded acknowledgement date, not the import/creation timestamp.
	filters = {"ackcode": ["!=", 0], "date": ["between", [scope.from_date, scope.to_date]]}
	if metric == "invoice_failures":
		filters["resend_of"] = ["is", "not set"]
		rows = [
			row
			for row in _pages(
				INVOICE_POSTING,
				filters,
				["name", "sales_invoice", "vfd_tax_invoice", "ackcode", "date", "rctnum"],
			)
			if frappe.has_permission(INVOICE_POSTING, "read", doc=row.name)
		]
		sales = _readable(
			SALES,
			[row.sales_invoice for row in rows if not row.vfd_tax_invoice],
			["company"],
			_company_filter(scope),
		)
		tax = _readable(
			TAX,
			[row.vfd_tax_invoice for row in rows if not row.sales_invoice],
			["company"],
			_company_filter(scope),
		)
		result = []
		for row in rows:
			if row.sales_invoice and not row.vfd_tax_invoice and row.sales_invoice in sales:
				parent_type, parent = SALES, sales[row.sales_invoice]
			elif row.vfd_tax_invoice and not row.sales_invoice and row.vfd_tax_invoice in tax:
				parent_type, parent = TAX, tax[row.vfd_tax_invoice]
			else:
				continue
			result.append(
				_detail(
					INVOICE_POSTING,
					row.name,
					parent.company,
					"Failed",
					row.date,
					counter=row.rctnum,
					ackcode=row.ackcode,
					parent_type=parent_type,
					parent=parent.name,
				)
			)
		return result

	if metric == "z_failures":
		rows = [
			row
			for row in _pages(Z_POSTING, filters, ["name", "vfd_z_report", "ackcode", "date", "znumber"])
			if frappe.has_permission(Z_POSTING, "read", doc=row.name)
		]
		reports = _readable(Z_REPORT, [row.vfd_z_report for row in rows], ["vfd_registration"])
		companies = _z_companies(list(reports.values()), scope)
		return [
			_detail(
				Z_POSTING,
				row.name,
				companies[row.vfd_z_report],
				"Failed",
				row.date,
				counter=row.znumber,
				ackcode=row.ackcode,
				parent_type=Z_REPORT,
				parent=row.vfd_z_report,
			)
			for row in rows
			if row.vfd_z_report in companies
		]
	frappe.throw(_("Unknown failure metric."))


def metric_rows(scope, metric):
	if metric not in METRICS:
		frappe.throw(_("Unknown VFD operations metric."))
	if metric.endswith("_failures"):
		return failure_rows(scope, metric)
	return queue_rows(scope, metric)


def _card(metric, filters=None):
	scope = normalize_filters(filters)
	return {
		"value": len(metric_rows(scope, metric)),
		"route": ["query-report", "VFD Operations Exceptions"],
		"route_options": {
			"metric": METRICS[metric],
			"company": scope.company,
			"from_date": str(scope.from_date),
			"to_date": str(scope.to_date),
		},
	}


@frappe.whitelist()
def sales_pending(filters=None):
	return _card("sales_pending", filters)


@frappe.whitelist()
def sales_failed(filters=None):
	return _card("sales_failed", filters)


@frappe.whitelist()
def tax_pending(filters=None):
	return _card("tax_pending", filters)


@frappe.whitelist()
def tax_failed(filters=None):
	return _card("tax_failed", filters)


@frappe.whitelist()
def z_pending(filters=None):
	return _card("z_pending", filters)


@frappe.whitelist()
def z_failed(filters=None):
	return _card("z_failed", filters)


@frappe.whitelist()
def invoice_failures(filters=None):
	return _card("invoice_failures", filters)


@frappe.whitelist()
def z_failures(filters=None):
	return _card("z_failures", filters)


def failure_trend(filters=None):
	scope = normalize_filters(filters)
	days = [scope.from_date + timedelta(days=i) for i in range((scope.to_date - scope.from_date).days + 1)]
	series = [
		("invoice_failures", _("Invoice posting failures")),
		("z_failures", _("Z report posting failures")),
	]
	datasets = []
	for metric, label in series:
		buckets = dict.fromkeys(days, 0)
		for row in failure_rows(scope, metric):
			buckets[getdate(row["date"])] += 1
		datasets.append({"name": label, "values": [buckets[day] for day in days]})
	return {"labels": [str(day) for day in days], "datasets": datasets}


def queue_chart(filters=None):
	scope = normalize_filters(filters)
	groups = ("sales", "tax", "z")
	return {
		"labels": [_("Sales Invoices"), _("VFD Tax Invoices"), _("Z Reports")],
		"datasets": [
			{
				"name": _(state.title()),
				"values": [len(queue_rows(scope, f"{group}_{state}")) for group in groups],
			}
			for state in ("pending", "failed")
		],
	}
