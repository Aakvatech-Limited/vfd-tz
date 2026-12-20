from datetime import date, datetime
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from vfd_tz.vfd_tz.api import tra_resend_analytics as resend
from vfd_tz.vfd_tz.api import vfd_operations_analytics as ops


class TestVFDAnalytics(UnitTestCase):
	def setUp(self):
		self.day = date(2026, 12, 18)
		self.filters = {"from_date": "2026-12-17", "to_date": "2026-12-19", "company": "A"}
		self.scope = frappe._dict(
			from_date=date(2026, 12, 17), to_date=date(2026, 12, 19), company="A", state=""
		)

	def row(self, **kwargs):
		return frappe._dict(kwargs)

	def test_resend_grain_and_uncertain(self):
		rows = [
			self.row(sales_invoice="SI-1", resend_state="Accepted"),
			self.row(sales_invoice="SI-1", resend_state="Rejected"),
			self.row(sales_invoice="SI-2", resend_state="In Progress"),
			self.row(sales_invoice="SI-3", resend_state="Unknown"),
		]
		counts = resend.summarize(rows)
		self.assertEqual((counts["total"], counts["unique"], counts["uncertain"]), (4, 3, 2))
		self.assertEqual(counts["accepted"], 1)

	def test_resend_chart_keeps_zero_days(self):
		rows = [self.row(sales_invoice="SI-1", resend_state="Rejected", creation=datetime(2026, 12, 18, 12))]
		with patch.object(resend, "get_attempts", return_value=(self.scope, rows)):
			result = resend.daily_chart()
		self.assertEqual(result["labels"], ["2026-12-17", "2026-12-18", "2026-12-19"])
		self.assertEqual(result["datasets"][1]["values"], [0, 1, 0])

	def test_operations_trend_separate_series(self):
		with (
			patch.object(ops, "normalize_filters", return_value=self.scope),
			patch.object(
				ops,
				"failure_rows",
				side_effect=[[{"date": self.day}, {"date": self.day}], [{"date": self.day}]],
			),
		):
			result = ops.failure_trend()
		self.assertEqual([d["values"] for d in result["datasets"]], [[0, 2, 0], [0, 1, 0]])

	def test_pending_invoice_queue_filters_and_permission(self):
		rows = [
			self.row(name="SI-1", company="A", vfd_status="Pending", vfd_date=self.day, vfd_gc=10),
			self.row(name="SI-2", company="A", vfd_status="Pending", vfd_date=self.day, vfd_gc=11),
		]
		with (
			patch.object(ops, "_pages", return_value=rows) as pages,
			patch.object(frappe, "has_permission", side_effect=lambda dt, perm, doc=None: doc != "SI-2"),
		):
			result = ops.queue_rows(self.scope, "sales_pending")
		self.assertEqual([r["document"] for r in result], ["SI-1"])
		self.assertEqual(
			pages.call_args.args[1],
			{"docstatus": 1, "is_return": 0, "vfd_posting_info": "", "vfd_status": "Pending", "company": "A"},
		)

	def test_invoice_failure_excludes_resend_dual_and_unreadable(self):
		rows = [
			self.row(
				name="POST-1", sales_invoice="SI-1", vfd_tax_invoice=None, ackcode=1, date=self.day, rctnum=10
			),
			self.row(
				name="POST-2", sales_invoice="SI-2", vfd_tax_invoice=None, ackcode=1, date=self.day, rctnum=11
			),
			self.row(
				name="POST-3",
				sales_invoice="SI-1",
				vfd_tax_invoice="TAX-1",
				ackcode=1,
				date=self.day,
				rctnum=11,
			),
		]
		with (
			patch.object(ops, "_pages", return_value=rows) as pages,
			patch.object(ops, "_readable", side_effect=[{"SI-1": self.row(name="SI-1", company="A")}, {}]),
			patch.object(frappe, "has_permission", return_value=True),
		):
			result = ops.failure_rows(self.scope, "invoice_failures")
		self.assertEqual([r["document"] for r in result], ["POST-1"])
		self.assertEqual(pages.call_args.args[1]["resend_of"], ["is", "not set"])
		self.assertEqual(pages.call_args.args[1]["ackcode"], ["!=", 0])
		self.assertEqual(
			pages.call_args.args[1]["date"], ["between", [self.scope.from_date, self.scope.to_date]]
		)

	def test_z_queue_registration_scope(self):
		rows = [
			self.row(name="Z-1", vfd_registration="REG-A", sent_status="Failed", date=self.day, znumber=1),
			self.row(name="Z-2", vfd_registration="REG-B", sent_status="Failed", date=self.day, znumber=2),
			self.row(name="Z-3", vfd_registration="REG-A", sent_status="Not Sent", date=self.day, znumber=3),
		]
		with (
			patch.object(ops, "_pages", return_value=rows),
			patch.object(ops, "_readable", return_value={"REG-A": self.row(company="A")}) as readable,
			patch.object(frappe, "has_permission", return_value=True),
		):
			result = ops.queue_rows(self.scope, "z_failed")
		self.assertEqual([r["document"] for r in result], ["Z-1"])
		self.assertEqual(readable.call_args.args[3], {"company": "A"})

	def test_card_drilldown_agrees_with_rows(self):
		with (
			patch.object(ops, "normalize_filters", return_value=self.scope),
			patch.object(ops, "metric_rows", return_value=[self.row(document="SI-1")]),
		):
			result = ops.sales_pending()
		self.assertEqual(result["value"], 1)
		self.assertEqual(result["route_options"]["metric"], "Sales Invoices Pending")
		self.assertEqual(result["route_options"]["company"], "A")

	def test_resend_outcome_chart_and_report(self):
		from vfd_tz.vfd_tz.report.tra_resend_audit import tra_resend_audit

		rows = [self.row(sales_invoice="SI-1", resend_state="Accepted")]
		with patch.object(resend, "get_attempts", return_value=(self.scope, rows)):
			result = resend.outcome_chart()
		self.assertEqual(result["datasets"][0]["values"], [1, 0, 0, 0])
		with patch.object(tra_resend_audit, "get_attempts", return_value=(self.scope, rows)):
			columns, data, _, _, summary = tra_resend_audit.execute()
		self.assertEqual(data, rows)
		self.assertEqual(columns[0]["fieldname"], "name")
		self.assertEqual(summary[0]["value"], 1)
