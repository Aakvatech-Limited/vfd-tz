/* Isolated UI wiring smoke test: no browser, Frappe site or TRA connection. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { randomUUID } = require("node:crypto");

let handlers;
let dialog;
let role = true;
let call;
let route;
const frappe = {
  user: { has_role: (name) => role && name === "System Manager" },
  ui: {
    form: { on: (_doctype, events) => (handlers = events) },
    Dialog: function (options) {
      dialog = options;
      this.show = () => {};
      this.hide = () => {};
      this.get_primary_btn = () => ({ prop() {} });
    },
  },
  call: (options) => (call = options),
  set_route: (...args) => (route = args),
  msgprint() {},
};

vm.runInNewContext(
  fs.readFileSync("vfd_tz/vfd_tz/api/sales_invoice.js", "utf8"),
  { frappe, __: (s) => s, crypto: { randomUUID } }
);

const buttons = {};
const frm = {
  doc: {
    name: "SI-TEST",
    docstatus: 1,
    vfd_status: "Success",
    vfd_posting_info: "ORIGINAL",
    is_return: 0,
    is_not_vfd_invoice: 0,
  },
  add_custom_button: (label, fn) => (buttons[label] = fn),
};
role = false;
handlers.make_vfd_btn(frm);
assert.equal(buttons["Resend to TRA"], undefined);
role = true;
handlers.make_vfd_btn(frm);
assert.equal(typeof buttons["Resend to TRA"], "function");
assert.equal(typeof buttons["TRA Resend History"], "function");
buttons["TRA Resend History"]();
assert.equal(frappe.route_options.sales_invoice, "SI-TEST");
assert.equal(frappe.route_options.resend_of[1], "set");
assert.equal(route[1], "VFD Invoice Posting Info");
buttons["Resend to TRA"]();
dialog.primary_action({ reason: "Missing at TRA", confirmed_missing: 0 });
assert.equal(call, undefined);
dialog.primary_action({ reason: "Missing at TRA", confirmed_missing: 1 });
assert.equal(call.method, "vfd_tz.vfd_tz.api.tra_resend.resend_to_tra");
assert.equal(call.type, "POST");
assert.equal(call.args.invoice_name, "SI-TEST");
assert.equal(call.args.confirmed_missing, 1);
assert.match(call.args.request_id, /^[a-f0-9-]{36}$/);
call.callback({ message: { state: "Accepted", posting_info: "NEW-ACK" } });
assert.equal(route[0], "Form");
assert.equal(route[2], "NEW-ACK");
console.log("PASS: role gating, confirmation, POST arguments and history form wiring");
