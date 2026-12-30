"""vfd_tz must keep its posting link on sites where csf_tz ships the same field."""

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from vfd_tz import migrate


class TestRestorePostingInfoLink(UnitTestCase):
	def restore(self, current_options):
		field = frappe._dict(options=current_options, saved=False)
		field.save = lambda **kwargs: field.update(saved=True)
		with (
			patch.object(migrate.frappe.db, "get_value", return_value=current_options),
			patch.object(migrate.frappe, "get_doc", return_value=field),
		):
			migrate.restore_posting_info_link()
		return field

	def test_link_changed_by_csf_tz_is_restored(self):
		field = self.restore("VFD Provider Posting")
		self.assertTrue(field.saved)
		self.assertEqual(field.options, "VFD Invoice Posting Info")

	def test_correct_link_is_left_alone(self):
		self.assertFalse(self.restore("VFD Invoice Posting Info").saved)

	def test_missing_field_is_ignored(self):
		self.assertFalse(self.restore(None).saved)

	def test_hook_is_registered(self):
		from vfd_tz import hooks

		self.assertIn("vfd_tz.migrate.restore_posting_info_link", hooks.after_migrate)
