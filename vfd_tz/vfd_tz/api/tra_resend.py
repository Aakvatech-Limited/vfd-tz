"""Explicit replay of an already acknowledged Sales Invoice receipt."""

import ast
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from uuid import UUID

import frappe
import requests
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from frappe import _
from frappe.utils import cint, now_datetime, time_diff_in_seconds
from redis.exceptions import LockError

from vfd_tz.api.utils import get_latest_registration_doc, to_base64
from vfd_tz.vfd_tz.doctype.vfd_token.vfd_token import get_token

POSTING_INFO = "VFD Invoice Posting Info"
COOLDOWN_SECONDS = 300
UNKNOWN_ACK = -1


def _reject(message):
	frappe.throw(message)


def _validate_invoice(invoice):
	invoice.check_permission("read")
	invoice.check_permission("write")
	if (
		invoice.docstatus != 1
		or invoice.is_return
		or invoice.is_not_vfd_invoice
		or invoice.vfd_status != "Success"
		or not invoice.vfd_posting_info
		or cint(invoice.vfd_gc) <= 0
	):
		_reject(_("Only submitted, successfully acknowledged fiscal Sales Invoices can be resent."))


def _registration(invoice):
	registration = get_latest_registration_doc(invoice.company, throw=False)
	if (
		not registration
		or registration.company != invoice.company
		or registration.serial != invoice.vfd_serial
		or registration.do_not_send_vfd
		or registration.is_blocked
		or registration.docstatus != 1
		or registration.r_status != "Active"
	):
		_reject(_("The active VFD Registration must match the original receipt and permit sending."))
	registration.check_permission("read")
	url = urlsplit(registration.url or "")
	if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
		_reject(_("The VFD Registration must have a valid HTTPS endpoint."))
	return registration


def _original_payload(invoice, original, registration):
	if (
		original.sales_invoice != invoice.name
		or original.vfd_tax_invoice
		or original.resend_of
		or original.ackcode != 0
		or cint(original.rctnum) != cint(invoice.vfd_gc)
	):
		_reject(_("The original successful acknowledgement does not match this invoice."))

	try:
		payload = original.req_data
		if isinstance(payload, str) and payload.startswith(("b'", 'b"')):
			payload = ast.literal_eval(payload)
		if isinstance(payload, str):
			payload = payload.encode("utf-8")
		if not isinstance(payload, bytes) or not payload:
			raise ValueError("Missing stored XML")
		root = ElementTree.fromstring(payload)
		receipt = root.find("RCT")
		if (
			root.tag != "EFDMS"
			or receipt is None
			or len(root.findall("RCT")) != 1
			or len(root.findall("EFDMSSIGNATURE")) != 1
			or not (root.findtext("EFDMSSIGNATURE") or "").strip()
		):
			raise ValueError("Missing receipt or signature")

		expected = {
			"GC": invoice.vfd_gc,
			"RCTNUM": invoice.vfd_gc,
			"DC": invoice.vfd_dc,
			"DATE": invoice.vfd_date,
			"RCTVNUM": invoice.vfd_rctvnum,
			"EFDSERIAL": registration.serial,
			"REGID": registration.regid,
			"TIN": registration.tin,
		}
		if any(
			not value or len(receipt.findall(tag)) != 1 or receipt.findtext(tag) != str(value)
			for tag, value in expected.items()
		):
			raise ValueError("Receipt identity mismatch")
		receipt_time = datetime.strptime(receipt.findtext("TIME"), "%H:%M:%S").time()
		invoice_time = datetime.strptime(str(invoice.vfd_time).split(".")[0], "%H:%M:%S").time()
		if receipt_time != invoice_time:
			raise ValueError("Receipt time mismatch")

		for tag, amount in (
			("TOTALS/TOTALTAXINCL", invoice.base_grand_total),
			("TOTALS/TOTALTAXEXCL", invoice.base_net_total),
		):
			if Decimal(receipt.findtext(tag)).quantize(Decimal("0.01")) != Decimal(str(amount)).quantize(
				Decimal("0.01")
			):
				raise ValueError("Receipt totals mismatch")

		original_headers = ast.literal_eval(original.req_headers or "{}")
		cert_serial = original_headers.get("Cert-Serial")
		if not cert_serial or cert_serial != to_base64(registration.cert_serial):
			raise ValueError("Original certificate does not match active registration")
	except (
		ValueError,
		TypeError,
		AttributeError,
		SyntaxError,
		InvalidOperation,
		ElementTree.ParseError,
		DefusedXmlException,
	):
		_reject(
			_("Original signed request is missing, invalid, or does not match the invoice and registration.")
		)
	return payload, cert_serial


def _result(attempt):
	return {
		"posting_info": attempt.name,
		"state": attempt.resend_state,
		"ackcode": attempt.ackcode,
		"ackmsg": attempt.ackmsg,
		"rctnum": attempt.rctnum,
	}


def _response_values(response, gc):
	"""Only a matching, structurally valid signed TRA acknowledgement is accepted."""
	values = {
		"resend_state": "Unknown",
		"ackcode": UNKNOWN_ACK,
		"ackmsg": _("TRA response could not be confirmed. Check the receipt with TRA before retrying."),
	}
	if response.status_code != 200:
		values["ackmsg"] = _("TRA returned HTTP {0}. Verify receipt status before retrying.").format(
			response.status_code
		)
		return values

	try:
		root = ElementTree.fromstring(response.content)
		ack = root.find("RCTACK")
		signature = root.findtext("EFDMSSIGNATURE")
		if (
			root.tag != "EFDMS"
			or ack is None
			or len(root.findall("RCTACK")) != 1
			or len(root.findall("EFDMSSIGNATURE")) != 1
			or not (signature or "").strip()
		):
			return values
		if len(ack.findall("ACKCODE")) != 1 or len(ack.findall("RCTNUM")) > 1:
			return values
		code = int(ack.findtext("ACKCODE"))
		receipt_number = ack.findtext("RCTNUM")
		# A success must contain the original GC; non-success may omit receipt number.
		if (code == 0 or receipt_number) and int(receipt_number or 0) != gc:
			return values
		ack_date = date.fromisoformat(ack.findtext("DATE"))
		ack_time = datetime.strptime(ack.findtext("TIME"), "%H:%M:%S").time()
		values.update(
			resend_state="Accepted" if code == 0 else "Rejected",
			ackcode=code,
			ackmsg=ack.findtext("ACKMSG") or "",
			date=str(ack_date),
			time=str(ack_time),
			efdmssignature=signature,
		)
	except (ValueError, TypeError, ElementTree.ParseError, DefusedXmlException) as _error:
		pass
	return values


@frappe.whitelist(methods=["POST"])
def resend_to_tra(invoice_name, reason, request_id, confirmed_missing=0, confirmed_uncertain=0):
	"""Replay exactly one original receipt, without changing Sales Invoice or its original ACK."""
	frappe.only_for("System Manager")
	if not frappe.has_permission(POSTING_INFO, "create"):
		frappe.throw(_("Posting Info create permission is required."), frappe.PermissionError)
	if not isinstance(invoice_name, str) or not invoice_name.strip():
		_reject(_("Sales Invoice is required."))
	if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
		_reject(_("Provide a resend reason of 5 to 500 characters."))
	if cint(confirmed_missing) != 1:
		_reject(_("Confirm that the original receipt is missing at TRA before resending."))
	try:
		request_id = str(UUID(request_id))
	except (ValueError, TypeError, AttributeError) as _error:
		_reject(_("Invalid resend request ID."))

	# Namespaced site lock prevents concurrent requests for the same invoice.
	lock = frappe.cache.lock(
		frappe.cache.make_key(f"vfd-tra-resend:{invoice_name.strip().casefold()}"), timeout=240
	)
	if not lock.acquire(blocking=False):
		_reject(_("A resend is already in progress for this invoice."))
	try:
		return _resend_locked(
			invoice_name.strip(), reason.strip(), request_id, cint(confirmed_uncertain) == 1
		)
	finally:
		try:
			lock.release()
		except LockError:
			# A persisted in-progress/unknown attempt will still require reconciliation.
			pass


def _resend_locked(invoice_name, reason, request_id, confirmed_uncertain):
	invoice = frappe.get_doc("Sales Invoice", invoice_name)
	_validate_invoice(invoice)
	original = frappe.get_doc(POSTING_INFO, invoice.vfd_posting_info)
	original.check_permission("read")

	existing = frappe.get_all(
		POSTING_INFO,
		filters={"sales_invoice": invoice.name, "resend_request_id": request_id},
		fields=["name", "resend_state", "ackcode", "ackmsg", "rctnum"],
		limit_page_length=1,
	)
	if existing:
		return _result(existing[0])

	latest = frappe.get_all(
		POSTING_INFO,
		filters={"sales_invoice": invoice.name, "resend_of": ["is", "set"]},
		fields=["name", "creation", "resend_state"],
		order_by="creation desc",
		limit_page_length=1,
	)
	if latest:
		if time_diff_in_seconds(now_datetime(), latest[0].creation) < COOLDOWN_SECONDS:
			_reject(_("A recent resend exists. Wait five minutes and verify the receipt with TRA."))
		if latest[0].resend_state in ("In Progress", "Unknown") and not confirmed_uncertain:
			_reject(_("The previous result is uncertain. Confirm directly with TRA before retrying."))

	registration = _registration(invoice)
	_original_payload(invoice, original, registration)
	token = (get_token(invoice.company) or {}).get("token")
	if not isinstance(token, str) or len(token.split()) != 2 or token.split()[0].lower() != "bearer":
		_reject(_("Unable to obtain a valid VFD token."))
	# Token refresh can change registration/block status; recheck before any receipt request.
	invoice.reload()
	_validate_invoice(invoice)
	if invoice.vfd_posting_info != original.name:
		_reject(_("The original posting link changed during authentication. Recheck the invoice."))
	original.reload()
	current = _registration(invoice)
	if current.name != registration.name:
		_reject(_("VFD Registration changed during authentication. Recheck the invoice."))
	payload, cert_serial = _original_payload(invoice, original, current)
	headers = {
		"Content-Type": "Application/xml",
		"Routing-Key": "vfdrct",
		"Cert-Serial": cert_serial,
		"Authorization": token,
	}

	# Persist intent before the external side effect so a process crash remains visible.
	attempt = frappe.get_doc(
		{
			"doctype": POSTING_INFO,
			"sales_invoice": invoice.name,
			"rctnum": invoice.vfd_gc,
			"ackcode": UNKNOWN_ACK,
			"ackmsg": _("Resend started; TRA acknowledgement not yet confirmed."),
			"resend_of": original.name,
			"resend_request_id": request_id,
			"resend_reason": reason,
			"resend_confirmed_uncertain": int(confirmed_uncertain),
			"resend_state": "In Progress",
			"req_data": payload.decode("utf-8"),
			"req_headers": str({**headers, "Authorization": "[REDACTED]"}),
		}
	)
	attempt.flags.tra_resend_attempt = True
	attempt.insert()
	frappe.db.commit()

	try:
		response = requests.post(
			current.url.rstrip("/") + "/api/efdmsRctInfo",
			headers=headers,
			data=payload,
			timeout=(10, 60),
			allow_redirects=False,
		)
		values = _response_values(response, cint(invoice.vfd_gc))
	except requests.RequestException:
		values = {
			"resend_state": "Unknown",
			"ackcode": UNKNOWN_ACK,
			"ackmsg": _("Transport error or timeout. Verify the receipt with TRA before retrying."),
		}

	# Update only the new audit record, never the original acknowledgement or invoice.
	frappe.db.set_value(POSTING_INFO, attempt.name, values)
	frappe.db.commit()
	attempt.update(values)
	return _result(attempt)
