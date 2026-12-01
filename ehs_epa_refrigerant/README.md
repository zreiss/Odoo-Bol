# EPA Refrigerant Controls — Odoo 19

## Included in this implementation

- Familiar customer EPA 608 account file, company-contact sharing, private proof,
  staff review, manager withdrawal/replacement, and retained credential versions.
- Company-level restricted category, manual product flag for cylinders outside
  that category, refrigerant designation and net pounds per base selling unit.
- Server checks before order confirmation/confirmed amendments, new quotation
  payment transactions, customer invoice posting, and customer stock handover.
- Retained invoice/handover evidence with a quantity-based FIFO union per exact
  sales line. A delivery and its later invoice are not counted as two sales.
- PDF/Excel retailer log with the attached form's 13 columns and account PDF.
- Optional auto-install website cart guard and Point of Sale protection modules.

## Deployment gate — not enabled automatically

EPA controls default OFF. Configure **Settings > Companies > EPA Controls**:
select the correct Refrigerants internal category and a launch date, review
product designation/net contents and customer evidence, then enable controls.
No categories, prices, costing, routes or historical orders are migrated.
Close and refresh all POS sessions before classification changes/enabling.
Restricted POS sales are not supported: use standard Sales counter orders.
Ordinary POS products retain offline checkout when classified metadata was
loaded; missing cached metadata is rejected before terminal payment.

**The custom rt_credit_limit / rt_sale_payment / Sola source is not available
in this repository. Full integration with those overrides remains UNVERIFIED.**
Install and test against the actual Staging integrations before enabling any
restriction in Production. This branch is not a claim of deployment or legal
certification. A gateway action taken outside Odoo's transaction creation
cannot be controlled by the core guards alone.

## Records and quantities

Sales Evidence lists immutable source records; source quantities can overlap.
Use **Sales > Reporting > EPA Refrigerant Sales** for deduplicated downloads.
The report preserves the first recorded invoice/handover date for matched units.
Credits and physical returns are separate adjustment-only rows; original gross
sales remain. Do not subtract both a return and its credit.

A source invoice spanning multiple order lines is flagged for review rather
than allocated by guess. Standalone manual invoice/delivery records are not
matched by product/name/date. These require documented operational reconciliation
before the log is used as a final consolidated compliance record. Automated
resolution of ambiguous standalone records is not implemented.

The customer account PDF summarizes the current credential, not the entire
retained version history. Historical files remain private and are linked from
retained sales evidence. No automatic deletion/purge is provided. Maintain
backups of both the database and file storage. Technical administrators with
database access are outside the application immutability boundary.

## Certificate entry

JPG/PNG/PDF up to 10 MB per file. Reviewers inspect readable proof, identity,
certification scope and employer evidence. There is no government-registry
verification or artificial expiration; Section 608 credentials do not expire.
License number is required by the requested store policy, not a claim that
federal rules require it on the invoice. No resale/609-only exceptions enabled.

## Verification

Run all changed module suites plus browser/PDF walkthroughs before deployment.
The account-only first stage had 14 passing tests. That prior result does NOT
verify the new transaction/reporting implementation; use the latest final QA
result for this branch. Staging integration requires the external custom source.
