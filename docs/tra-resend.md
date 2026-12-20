# Resend to TRA (Frappe/ERPNext v16)

## When to use

A Sales Invoice already has a genuine successful VFD acknowledgement, but TRA confirms that its original receipt is missing. This is **not** the ordinary Pending/Failed retry process and is not a way to issue a new fiscal receipt.

Prerequisites: Frappe/ERPNext 16, the v16 VFD TZ app, a submitted fiscal non-return Sales Invoice marked Success, an original linked ACKCODE 0 with the intact signed request and certificate identity, and the matching active HTTPS VFD Registration. The operator must be a System Manager with Sales Invoice read/write and Posting Info read/create permissions. No new settings or credentials are needed.

## First use

1. Open the Sales Invoice and its original receipt verification URL. Confirm with TRA that the receipt is genuinely missing (portal delays alone are not proof).
2. From the **VFD** button group choose **Resend to TRA**. Enter the reason and confirm the receipt is missing. If a previous outcome was uncertain, confirm directly with TRA before selecting the additional checkbox.
3. Submit once. The action obtains a current VFD token and sends the original signed XML unchanged. It does not allocate a GC or change the invoice, VFD UIN, receipt date, original acknowledgement, or backlink.
4. Review the new **VFD Invoice Posting Info** attempt. Accepted means a structurally valid signed acknowledgement with ACKCODE 0 and matching receipt number was received; it does not independently prove portal visibility. Rejected means a nonzero ACK was received; Unknown means the result could not be established. The signature is retained, not independently cryptographically verified by this action.
5. Verify again directly at TRA. For an unknown result or a timeout, never blindly retry. A new attempt requires a fresh confirmation and reason after a five-minute cooldown; uncertain prior results require explicit TRA confirmation.

Open **VFD → TRA Resend History** on the invoice to see attempts. Each attempt has its own posting info, original link, user (owner), request ID, time (creation), reason, state, acknowledgement details and signed request. Auth headers on new attempts redact the token. Ordinary document edits and deletions of resend attempts are blocked; the dedicated action finalizes only its newly created audit record. In Progress records denote an interrupted or ongoing request; do not treat them as success.

## Upgrade / rollout

After the reviewed branch is deployed, run `bench --site <test-site> migrate`, `bench build --app vfd_tz`, and restart as needed. This adds optional audit fields to the existing Posting Info DocType without backfilling or modifying legacy receipts. Ordinary scheduled posting continues using original posting records only for local ACK recovery.

On a disposable v16 site with a TRA test/stub endpoint, verify the permitted and denied roles, original XML/GC equality, ACK0, nonzero ACK, malformed/timeout outcomes, duplicate-click handling, original ledger/acknowledgement preservation, and the history route. Never use a live fiscal receipt merely to test the feature.

## Operational measures

The native Posting Info history list supports filtering by original receipt and resend outcome. Count resend attempts using only records with `resend_of` set, grouped by `resend_state`, creation time and company via the linked Sales Invoice. Receipt-level counts must deduplicate by Sales Invoice; they are not counts of fiscal receipts or sales. Dedicated role/company-scoped BI cards/charts/dashboard and native navigation exports require installed-site validation before release readiness.

For the new operational dashboard and separate resend audit metrics, see [VFD Analytics](vfd-operations-dashboard.md).
