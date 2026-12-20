# VFD Operations and TRA Resend Analytics

Open **VFD Analytics** in Desk, or choose **VFD > VFD Operations Dashboard** on a Sales Invoice. Both dashboards and both drill-down reports are shipped as standard app records (no manual setup). System Manager is required; normal source-document permissions are also enforced. Run the usual app migration on a test site before production.

## Coverage and counting rules

| Metric | Source and grain | Period |
|---|---|---|
| Sales Invoices Pending / Failed | Submitted non-return Sales Invoice; blank VFD posting link; matching VFD status (same queue filters as sender) | Current |
| VFD Tax Invoices Pending / Failed | Same filters on VFD Tax Invoice | Current |
| Z Reports Pending / Failed | Submitted VFD Z Report with non-success sent status; Failed is separate from all other unsent states | Current |
| Invoice Posting Failures | Non-zero ACK on ordinary VFD Invoice Posting Info, with a readable linked Sales Invoice or standalone VFD Tax Invoice; explicit resend attempts excluded | Stored ACK date |
| Z Report Posting Failures | Non-zero ACK on VFD Z Report Posting Info, linked to a readable Z Report and registration | Stored ACK date |
| TRA Resend Attempts / Accepted / Rejected / Uncertain / Unique Invoices | Separate audit rows, state and distinct Sales Invoice; uncertain combines Unknown and In Progress | Attempt creation date |

Current queue numbers ignore the chart date range. They include backlog for disabled registrations and do not guarantee eligibility to transmit immediately. Failure counts count recorded **attempts**, not unique invoices. The default time period is the latest 30 calendar days including today; custom chart and report filters support up to 366 days and company selection. No company filter means all readable linked companies; Z company is resolved through VFD Registration. Reports are drill-downs from number cards. Dashboards do not transmit or alter anything and are not fiscal turnover reports.

### Historical migration caveats

Posting failures use the stored acknowledgement date, not the date a historical posting row was imported. Records without a usable date or readable/unambiguous source link cannot be attributed and are excluded. The existing Z Report HTTP non-200 branch builds but does not save a posting-info record, and network exceptions may not have a recorded ACK. Consequently historical chart counts reflect **recorded** failure events, not all actual transmission issues; current failed Z Reports remain visible in the queue. This PR does not change the Z sender or fabricate missing historical events. Explicit resends performed outside the new audited action are not retrospectively inferred.

## Pilot acceptance (pending on a Frappe v16 bench)

- Migrate and verify both native dashboards, VFD Analytics workspace, thirteen cards, four charts and two reports.
- Compare each count with its drill-down for a company; check current queues and historical imported ACK dates, and verify empty days are zero.
- Confirm explicit resend attempts never enter ordinary posting-failure counts and distinct invoice count does not increase for a second attempt.
- Confirm a restricted user cannot access another company's records via direct RPC or report filters and a non-System Manager is denied.
- Check that both Dashboard links and the Sales Invoice VFD menu open the intended dashboard; verify the installed v16 minor's native navigation and rendering.
- Verify performance on representative data. No TRA call or production invoice changes are necessary for analytics acceptance.
