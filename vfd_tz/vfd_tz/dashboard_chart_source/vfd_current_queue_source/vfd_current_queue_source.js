frappe.provide("frappe.dashboards.chart_sources");
frappe.dashboards.chart_sources["VFD Current Queue Source"] = {
  method:
    "vfd_tz.vfd_tz.dashboard_chart_source.vfd_current_queue_source.vfd_current_queue_source.get",
  filters: [
    {
      fieldname: "company",
      label: __("Company"),
      fieldtype: "Link",
      options: "Company",
    },
  ],
};
