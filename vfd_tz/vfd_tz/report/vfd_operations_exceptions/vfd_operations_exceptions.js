frappe.query_reports["VFD Operations Exceptions"] = {
  filters: [
    {
      fieldname: "metric",
      label: __("Metric"),
      fieldtype: "Select",
      options:
        "Sales Invoices Pending\nSales Invoices Failed\nVFD Tax Invoices Pending\nVFD Tax Invoices Failed\nZ Reports Pending\nZ Reports Failed\nInvoice Posting Failures (30d)\nZ Report Posting Failures (30d)",
      default: "Sales Invoices Pending",
      reqd: 1,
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
