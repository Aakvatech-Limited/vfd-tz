frappe.ui.form.on("Sales Invoice", {
  onload: function (frm) {
    frm.trigger("make_vfd_btn");
  },
  refresh: function (frm) {
    frm.trigger("make_vfd_btn");
  },
  make_vfd_btn: function (frm) {
    if (frappe.user.has_role("System Manager")) {
      frm.add_custom_button(
        __("VFD Operations Dashboard"),
        () => frappe.set_route("dashboard-view", "VFD Operations"),
        __("VFD")
      );
    }
    if (
      frm.doc.docstatus === 1 &&
      frm.doc.vfd_status === "Success" &&
      frm.doc.vfd_posting_info &&
      !frm.doc.is_return &&
      !frm.doc.is_not_vfd_invoice &&
      frappe.user.has_role("System Manager")
    ) {
      frm.add_custom_button(
        __("Resend to TRA"),
        () => {
          resend_to_tra(frm);
        },
        __("VFD")
      );
      frm.add_custom_button(
        __("TRA Resend History"),
        () => {
          frappe.route_options = {
            sales_invoice: frm.doc.name,
            resend_of: ["is", "set"],
          };
          frappe.set_route("List", "VFD Invoice Posting Info");
        },
        __("VFD")
      );
    }

    if (
      frm.doc.docstatus == 1 &&
      frm.doc.vfd_status != "Success" &&
      !frm.doc.is_return
    ) {
      frm.add_custom_button(__("Generate VFD"), function () {
        if (!frm.doc.vfd_cust_id) {
          frappe.msgprint({
            title: __("Confirmation Required"),
            message: __("Are you sure you want to send VFD without TIN"),
            primary_action: {
              label: "Proceed",
              action(values) {
                generate_vfd(frm);
                cur_dialog.cancel();
              },
            },
          });
        } else if (
          frm.doc.vfd_cust_id &&
          frm.doc.vfd_cust_id != frm.doc.tax_id
        ) {
          frappe.msgprint({
            title: __("Confirmation Required"),
            message: __("TIN an VFD Customer ID mismatch"),
            primary_action: {
              label: "Proceed",
              action(values) {
                generate_vfd(frm);
                cur_dialog.cancel();
              },
            },
          });
        } else {
          generate_vfd(frm);
        }
      });
    }
  },
});

function generate_vfd(frm) {
  frappe.dom.freeze(__("Generating VFD..."));
  frappe.call({
    method: "vfd_tz.vfd_tz.api.sales_invoice.enqueue_posting_vfd_invoice",
    args: {
      invoice_name: frm.doc.name,
    },
    callback: function (r) {
      if (!r.exc) {
        frm.reload_doc();
        frappe.show_alert({
          message: __("VFD Generated"),
          indicator: "green",
        });
      } else {
        frappe.msgprint(__("Error generating VFD"));
      }
      frappe.dom.unfreeze();
    },
  });
}

function resend_to_tra(frm) {
  const request_id = crypto.randomUUID();
  const dialog = new frappe.ui.Dialog({
    title: __("Resend to TRA"),
    fields: [
      {
        fieldtype: "HTML",
        options: __(
          "The original signed receipt will be resent with the same GC, date and receipt number. The existing acknowledgement will not be changed."
        ),
      },
      {
        fieldname: "reason",
        fieldtype: "Small Text",
        label: __("Reason"),
        reqd: 1,
      },
      {
        fieldname: "confirmed_missing",
        fieldtype: "Check",
        label: __("I verified that the original receipt is missing at TRA"),
        reqd: 1,
      },
      {
        fieldname: "confirmed_uncertain",
        fieldtype: "Check",
        label: __(
          "If an earlier resend was uncertain, TRA confirmed the receipt is still missing"
        ),
      },
    ],
    primary_action_label: __("Resend Original Receipt"),
    primary_action(values) {
      if (!values.confirmed_missing) {
        frappe.msgprint(__("Verify that the receipt is missing at TRA first."));
        return;
      }
      dialog.get_primary_btn().prop("disabled", true);
      frappe.call({
        method: "vfd_tz.vfd_tz.api.tra_resend.resend_to_tra",
        type: "POST",
        args: {
          invoice_name: frm.doc.name,
          reason: values.reason,
          request_id,
          confirmed_missing: values.confirmed_missing,
          confirmed_uncertain: values.confirmed_uncertain,
        },
        freeze: true,
        freeze_message: __("Resending original receipt..."),
        callback(r) {
          if (!r.exc && r.message) {
            dialog.hide();
            const result = r.message;
            if (result.state === "Accepted") {
              frappe.msgprint(
                __(
                  "TRA accepted the replay. Verify the original receipt on TRA."
                )
              );
            } else {
              frappe.msgprint(
                __(
                  "Resend not confirmed. Check TRA before taking any further action."
                )
              );
            }
            frappe.set_route(
              "Form",
              "VFD Invoice Posting Info",
              result.posting_info
            );
          }
        },
        always() {
          dialog.get_primary_btn().prop("disabled", false);
        },
      });
    },
  });
  dialog.show();
}
