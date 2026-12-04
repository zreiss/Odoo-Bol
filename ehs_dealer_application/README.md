# Eastern HVAC dealer applications

Odoo 19 module. Install **Eastern HVAC Dealer Applications** after deploying this repository. Dependencies: Website, Contacts and Accounting. No existing customer is marked pending by installation.

## Use

- Share `https://<your-website>/dealer-application` after staging approval and production installation.
- In Settings → Users, grant **Dealer Applications / Reviewer** only to staff authorized to read credit, bank and guarantor information. Settings administrators inherit the role.
- Review under **Contacts → Dealer Applications**. Pending Review is the default filter; remove it for history. Open an application, inspect documents, approve or enter a rejection reason and reject.
- Customer contacts display the latest dealer review state. This is informational only: it never blocks sales, grants credit, changes payment terms or creates a login.

## Records and privacy

Submissions create a new company customer and a separate, company-restricted application. Public submissions never overwrite or match an existing customer. Review duplicates through normal internal master-data procedures before transacting. Basic company address and owner email/phone appear on the customer; all original application answers, financial references, tax ID, guarantee, signatures and files remain on the restricted application. Files are private binary attachments tied to that record. There is no applicant detail URL, access token, follow-up email or public record access. No SSN is collected.

The form includes EPA Type, HVAC Contractors (instead of Export), truck and technician counts, four optional trade references, two optional bank references, incorporation/resale/financial uploads, and two electronic signatures with explicit consent. Company/contact/organization/count/signature fields marked with * are required; unused references and non-applicable uploads may be blank. US states are matched to the customer address when recognized; the original state answer is always retained.

The submitted application is read-only, apart from internal notes and a one-time audited approval/rejection decision. Credit and guarantee text are copied onto each application so later copy changes do not alter signed terms. Only spacing/OCR corrections and replacement of the PDF's `(your company)` placeholder with its named legal entity were made. Have your legal adviser review electronic consent, credit-report authorization and guarantee language before publication; this module does not certify legal enforceability or perform a credit check.

## Safeguards and operation

CSRF, honeypot, session nonce, duplicate-submit protection, hashed-IP throttling (five successful applications/hour), 5 MB/file bounds and PDF/PNG/JPEG checks are included. Signature images must be nonblank PNGs. No financial information is saved to browser storage. CAPTCHA uses the website's existing reCAPTCHA integration when configured; configure and test production keys before broad public distribution. Rate limiting assumes Odoo's normal trusted-proxy configuration; do not trust arbitrary forwarded headers.

The application uses server-rendered fields and native Odoo signature components. Labels/structure are module-defined; do not restructure functional inputs in the website editor. Website header/footer remain your existing theme; module CSS is scoped to this application. No global theme changes are installed. Set retention/access policies for financial documents, maintain encrypted transport/backups and add malware scanning at your document ingress if required. File format checks are not antivirus scanning.

## Tests

Module suite includes schema/validation, review transitions, direct-decision bypass, ordinary/portal/public/other-company access denial, attachment privacy, customer creation, replay prevention, no-login creation, rejected uploads and CSRF, full signed public submission tour and internal review tour.
