# European e-invoicing · France AP to corporate ERP

[![AP exchange](https://github.com/zinc1018/enterprise-e-invoicing-integration/actions/workflows/checks.yml/badge.svg)](https://github.com/zinc1018/enterprise-e-invoicing-integration/actions/workflows/checks.yml) · [Architecture and controls](docs/design.md) · [Scénario en français](docs/fr.md) · [SQL Server reporting](sql/review.sql)

**An invoice balances. Can the French AP team release it to the group ERP?** Open AP-102. Every financial check passes, but the warehouse has recorded only three of the five units billed. The middleware keeps the document on hold and creates no ERP message.

This portfolio case study follows a French accounts payable team working with a corporate finance team in Canada or the US. The local team needs the source document, invoice lines and VAT details in French or English. Group finance needs a consistent supplier key, transaction currency and evidence of what the ERP received.

![Bilingual AP workbench showing the source queue, invoice lines, charges, allowances, two VAT groups and acknowledgement history](docs/dashboard.png)

## Run the case study

With Python 3.12 from the repository root, run `python3 app.py serve --seed`. On Windows use `py -3.12 app.py serve --seed`. Alternatively run `docker compose up -d --build --wait`. Choose one method at a time. Open [the workbench](http://127.0.0.1:8090) and switch languages with **FR** or **EN**. Stop with Ctrl+C or `docker compose down`.

The first start loads ten [synthetic document envelopes](samples/intake.json). Eight are held and two receive mock acknowledgements. The API counts documents across currencies. Amounts remain in their original currency.

| Open | What to inspect | Decision |
|---|---|---|
| AP-101 | €180 in lines + €10 charge − €5 allowance + €29.50 VAT across two groups | €214.50 acknowledged |
| AP-102 | All amounts reconcile, two units still outstanding | Hold for receiving |
| AP-103 | €120.01 declared against €120.00 calculated | Hold for finance |
| AP-104 | Canadian-dollar invoice with a matching CAD order | CAD 120.00 acknowledged separately |
| AP-105 | Source supplier has no corporate vendor mapping | Hold for master data |
| AP-106 and AP-107 | Header-only credit note and missing VAT breakdown | Missing evidence |
| AP-108 | Invoice without a PO | Separate review |
| FR-109 | Two XML candidates in one package | Preserve both, select neither |
| FR-110 | Same business invoice under a different source ID | Block duplicate handoff |

## Integration architecture

```mermaid
flowchart TD
    A["Document service fixture"] --> B["Receipt and original XML"]
    B --> C{"One released XML?"}
    C -->|Yes| D["Canonical header, lines and VAT"]
    C -->|No| H["Review hold"]
    D --> E["Supplier, duplicate and financial checks"]
    E --> F{"Eligible for handoff?"}
    F -->|No| H
    F -->|Yes| G["Corporate ERP outbox"]
    G --> I["Mock receiver"]
    I -->|Receipt confirmed| J["Acknowledged"]
    I -->|Missing acknowledgement| G
    H --> K["English / French workbench"]
    J --> K
```

[Document intake](adapter.py) preserves source identity and version. [Extraction](invoice.py) creates a common financial record. [Control storage](ledger.py) separates original bytes, matching results, delivery messages and receipts. The [workbench API](app.py) exposes a read-only projection. Acknowledgement confirms receipt only. Posting and payment remain outside this application.

## Evidence and limits

- Run `python3 -m unittest discover -s tests -v` for the control suite. CI also starts Docker and exercises language switching, document selection, missing data and outage behaviour in Chrome.
- Reproduce a [lost acknowledgement](docs/design.md#retry-an-acknowledgement) or inspect the [control mapping](docs/design.md#control-map).
- SQLite runs the demo. The [T-SQL procedure](sql/review.sql) is a proposed SQL Server reporting adapter. Validation against a SQL Server instance is pending.
- The implementation uses synthetic data, a local document adapter and a mock ERP. The XML fixtures use selected UBL elements. Full UBL validation, EN 16931 validation, French platform connectivity, tax determination and statutory reporting are outside scope. This project makes no regulatory certification claim.

Use only synthetic files on a local machine. The demonstration has no authentication or transport encryption.
