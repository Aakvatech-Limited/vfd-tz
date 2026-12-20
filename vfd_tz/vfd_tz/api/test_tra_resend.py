from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests import UnitTestCase

from vfd_tz.vfd_tz.api import tra_resend as resend

REQUEST_ID = "d685491a-f67c-4614-b620-32eba4a8aee4"
PAYLOAD = (
	b"<?xml version='1.0' encoding='UTF-8'?>"
	b"<EFDMS><RCT><GC>71375</GC><RCTNUM>71375</RCTNUM>"
	b"<DC>26</DC><DATE>2026-11-18</DATE><TIME>12:19:15</TIME>"
	b"<RCTVNUM>TEST71375</RCTVNUM><EFDSERIAL>SERIAL</EFDSERIAL>"
	b"<REGID>REGID</REGID><TIN>123456789</TIN><TOTALS>"
	b"<TOTALTAXINCL>1156000.00</TOTALTAXINCL>"
	b"<TOTALTAXEXCL>979661.02</TOTALTAXEXCL></TOTALS></RCT>"
	b"<EFDMSSIGNATURE>original-signature</EFDMSSIGNATURE></EFDMS>"
)


def response(code=0, receipt=71375, http_status=200):
	return SimpleNamespace(
		status_code=http_status,
		content=(
			f"<EFDMS><RCTACK><ACKCODE>{code}</ACKCODE><ACKMSG>Message</ACKMSG>"
			f"<RCTNUM>{receipt}</RCTNUM><DATE>2026-12-19</DATE><TIME>10:17:39</TIME>"
			"</RCTACK><EFDMSSIGNATURE>reply-signature</EFDMSSIGNATURE></EFDMS>"
		).encode(),
	)


class TestTRAResend(UnitTestCase):
	def setUp(self):
		self.invoice = SimpleNamespace(
			name="SI-TEST",
			company="Test Company",
			docstatus=1,
			is_return=0,
			is_not_vfd_invoice=0,
			vfd_status="Success",
			vfd_posting_info="ORIGINAL",
			vfd_gc=71375,
			vfd_dc=26,
			vfd_date="2026-11-18",
			vfd_time=timedelta(hours=12, minutes=19, seconds=15, microseconds=200000),
			vfd_rctvnum="TEST71375",
			vfd_serial="SERIAL",
			base_grand_total=1156000,
			base_net_total=979661.02,
			check_permission=MagicMock(),
			reload=MagicMock(),
		)
		self.original = SimpleNamespace(
			name="ORIGINAL",
			sales_invoice=self.invoice.name,
			vfd_tax_invoice=None,
			resend_of=None,
			ackcode=0,
			rctnum=71375,
			req_data=PAYLOAD.decode(),
			req_headers="{'Cert-Serial': 'Q0VSVA==', 'Authorization': 'old-secret'}",
			check_permission=MagicMock(),
			reload=MagicMock(),
		)
		self.registration = SimpleNamespace(
			name="REGISTRATION",
			company=self.invoice.company,
			serial="SERIAL",
			cert_serial="CERT",
			regid="REGID",
			tin="123456789",
			docstatus=1,
			r_status="Active",
			do_not_send_vfd=0,
			is_blocked=0,
			url="https://example.invalid",
			check_permission=MagicMock(),
		)

	def test_original_exact_bytes_preserved(self):
		payload, cert = resend._original_payload(self.invoice, self.original, self.registration)
		self.assertEqual(payload, PAYLOAD)
		self.assertEqual(cert, "Q0VSVA==")
		self.original.req_data = repr(PAYLOAD)
		self.assertEqual(resend._original_payload(self.invoice, self.original, self.registration)[0], PAYLOAD)

	def test_wrong_payload_identity_rejected(self):
		for old, new in (
			(b"71375</GC>", b"71376</GC>"),
			(b"SERIAL</EFDSERIAL>", b"OTHER</EFDSERIAL>"),
			(b"2026-11-18", b"2026-11-19"),
			(b"12:19:15", b"12:19:16"),
			(b"1156000.00", b"1156001.00"),
		):
			with self.subTest(old=old):
				self.original.req_data = PAYLOAD.replace(old, new).decode()
				with self.assertRaises(frappe.ValidationError):
					resend._original_payload(self.invoice, self.original, self.registration)

	def test_wrong_certificate_and_ack_rejected(self):
		self.registration.cert_serial = "OTHER"
		with self.assertRaises(frappe.ValidationError):
			resend._original_payload(self.invoice, self.original, self.registration)
		self.registration.cert_serial = "CERT"
		self.original.ackcode = 1
		with self.assertRaises(frappe.ValidationError):
			resend._original_payload(self.invoice, self.original, self.registration)

	def test_wrong_invoice_and_missing_payload_rejected(self):
		self.original.sales_invoice = "ANOTHER"
		with self.assertRaises(frappe.ValidationError):
			resend._original_payload(self.invoice, self.original, self.registration)
		self.original.sales_invoice = self.invoice.name
		self.original.req_data = None
		with self.assertRaises(frappe.ValidationError):
			resend._original_payload(self.invoice, self.original, self.registration)

	def test_unsubmitted_and_excluded_invoices_rejected(self):
		self.invoice.docstatus = 0
		with self.assertRaises(frappe.ValidationError):
			resend._validate_invoice(self.invoice)
		self.invoice.docstatus = 1
		self.invoice.is_not_vfd_invoice = 1
		with self.assertRaises(frappe.ValidationError):
			resend._validate_invoice(self.invoice)

	def test_registration_block_rejected(self):
		self.registration.is_blocked = 1
		with patch.object(resend, "get_latest_registration_doc", return_value=self.registration):
			with self.assertRaises(frappe.ValidationError):
				resend._registration(self.invoice)

	def test_response_accept_reject_and_ambiguous(self):
		accepted = resend._response_values(response(), 71375)
		self.assertEqual(accepted["resend_state"], "Accepted")
		self.assertEqual(accepted["ackcode"], 0)
		self.assertEqual(accepted["efdmssignature"], "reply-signature")
		self.assertEqual(resend._response_values(response(code=5), 71375)["resend_state"], "Rejected")
		for result in (
			response(receipt=71376),
			response(http_status=500),
			SimpleNamespace(status_code=200, content=b"not XML"),
			SimpleNamespace(status_code=200, content=b"<EFDMS/>"),
		):
			with self.subTest(result=result):
				values = resend._response_values(result, 71375)
				self.assertEqual(values["resend_state"], "Unknown")
				self.assertEqual(values["ackcode"], -1)

	def _perform(self, post, rows=None):
		attempt = MagicMock()
		attempt.name = "NEW-ACK"
		attempt.rctnum = self.invoice.vfd_gc
		attempt.update.side_effect = lambda values: attempt.__dict__.update(values)
		docs = MagicMock(side_effect=[self.invoice, self.original, attempt])
		with (
			patch.object(resend.frappe, "get_doc", docs),
			patch.object(resend.frappe, "get_all", side_effect=rows or [[], []]),
			patch.object(resend, "_registration", return_value=self.registration),
			patch.object(resend, "get_token", return_value={"token": "bearer fresh-secret"}),
			patch.object(resend.requests, "post", post),
			patch.object(resend.frappe.db, "commit") as commit,
			patch.object(resend.frappe.db, "set_value") as write,
		):
			result = resend._resend_locked(self.invoice.name, "Missing at TRA", REQUEST_ID, False)
		return result, docs, attempt, commit, write

	def test_resend_persists_new_attempt_without_modifying_original(self):
		post = MagicMock(return_value=response())
		result, docs, attempt, commit, write = self._perform(post)
		self.assertEqual(result["state"], "Accepted")
		self.assertEqual(result["posting_info"], "NEW-ACK")
		post.assert_called_once()
		self.assertEqual(post.call_args.kwargs["data"], PAYLOAD)
		self.assertFalse(post.call_args.kwargs["allow_redirects"])
		attempt.insert.assert_called_once_with()
		audit = docs.call_args.args[0]
		self.assertEqual(audit["resend_of"], "ORIGINAL")
		self.assertEqual(audit["ackcode"], -1)
		self.assertNotIn("fresh-secret", audit["req_headers"])
		self.assertNotIn("old-secret", audit["req_headers"])
		self.assertEqual(audit["resend_state"], "In Progress")
		self.assertEqual(commit.call_count, 2)
		write.assert_called_once()
		self.assertEqual(write.call_args.args[:2], (resend.POSTING_INFO, "NEW-ACK"))
		self.assertEqual(self.invoice.vfd_posting_info, "ORIGINAL")
		self.assertEqual(self.invoice.vfd_gc, 71375)
		self.assertEqual(self.original.ackcode, 0)

	def test_timeout_audited_as_unknown_not_success(self):
		post = MagicMock(side_effect=requests.Timeout)
		result, _, _, _, write = self._perform(post)
		self.assertEqual(result["state"], "Unknown")
		self.assertEqual(write.call_args.args[2]["ackcode"], -1)
		self.assertEqual(self.invoice.vfd_posting_info, "ORIGINAL")

	def test_same_request_is_idempotent(self):
		existing = SimpleNamespace(
			name="PRIOR", resend_state="Accepted", ackcode=0, ackmsg="Success", rctnum=71375
		)
		post = MagicMock()
		result, _, _, _, write = self._perform(post, rows=[[existing]])
		self.assertEqual(result["posting_info"], "PRIOR")
		post.assert_not_called()
		write.assert_not_called()

	def test_recent_or_uncertain_attempt_blocks_retry(self):
		for previous in (
			SimpleNamespace(creation=datetime.now(), resend_state="Accepted"),
			SimpleNamespace(creation=datetime(2020, 1, 1), resend_state="Unknown"),
		):
			with self.subTest(previous=previous):
				with patch.object(resend.requests, "post") as post:
					with self.assertRaises(frappe.ValidationError):
						self._perform(post, rows=[[], [previous]])
					post.assert_not_called()

	def test_requires_system_manager_and_confirmation(self):
		with patch.object(resend.frappe, "only_for", side_effect=frappe.PermissionError):
			with self.assertRaises(frappe.PermissionError):
				resend.resend_to_tra("SI-TEST", "Missing at TRA", REQUEST_ID, 1)
		with (
			patch.object(resend.frappe, "only_for"),
			patch.object(resend.frappe, "has_permission", return_value=True),
		):
			with self.assertRaises(frappe.ValidationError):
				resend.resend_to_tra("SI-TEST", "Missing at TRA", REQUEST_ID, 0)

	def test_concurrent_request_does_not_send(self):
		cache = MagicMock()
		cache.lock.return_value.acquire.return_value = False
		with (
			patch.object(resend.frappe, "only_for"),
			patch.object(resend.frappe, "has_permission", return_value=True),
			patch.object(resend.frappe, "cache", cache),
			patch.object(resend, "_resend_locked") as run,
		):
			with self.assertRaises(frappe.ValidationError):
				resend.resend_to_tra("SI-TEST", "Missing at TRA", REQUEST_ID, 1)
			run.assert_not_called()

	def test_invoice_permission_is_enforced(self):
		self.invoice.check_permission.side_effect = frappe.PermissionError
		with self.assertRaises(frappe.PermissionError):
			resend._validate_invoice(self.invoice)
