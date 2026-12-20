# Copyright (c) 2020, Aakvatech and contributors
# For license information, please see license.txt


import frappe
from frappe import _
from frappe.model.document import Document


class VFDInvoicePostingInfo(Document):
	def validate(self):
		previous = self.get_doc_before_save()
		if previous and previous.resend_of:
			frappe.throw(_("TRA resend audit records cannot be edited."))
		if self.resend_of and not self.flags.tra_resend_attempt:
			frappe.throw(_("Create TRA resend audit records using the Resend to TRA action."))

	def on_trash(self):
		if self.resend_of:
			frappe.throw(_("TRA resend audit records cannot be deleted."))
