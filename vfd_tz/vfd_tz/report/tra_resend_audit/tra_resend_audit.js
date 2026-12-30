frappe.query_reports["TRA Resend Audit"] = {
  filters: [
    {
      fieldname: "state",
      label: __("Outcome"),
      fieldtype: "Select",
      options: "\nAccepted\nRejected\nUnknown\nIn Progress\nUncertain",
    },
    {
      fieldname: "company",
      label: __("Company"),
      fieldtype: "Link",
      options: "Company",
    },
    {
      fieldname: "from_date",
      label: __("From Date"),
      fieldtype: "Date",
      default: frappe.datetime.add_days(frappe.datetime.get_today(), -29),
    },
    {
      fieldname: "to_date",
      label: __("To Date"),
      fieldtype: "Date",
      default: frappe.datetime.get_today(),
    },
  ],
};
