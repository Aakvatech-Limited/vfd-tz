frappe.provide("frappe.dashboards.chart_sources");
frappe.dashboards.chart_sources["VFD Posting Failure Trend Source"] = {
  method:
    "vfd_tz.vfd_tz.dashboard_chart_source.vfd_posting_failure_trend_source.vfd_posting_failure_trend_source.get",
  filters: [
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
