# European e-invoicing middleware · France AP to corporate ERP

[![AP exchange](https://github.com/zinc1018/enterprise-e-invoicing-integration/actions/workflows/checks.yml/badge.svg)](https://github.com/zinc1018/enterprise-e-invoicing-integration/actions/workflows/checks.yml) · [Middleware source](middleware/) · [Architecture and controls](docs/design.md) · [Scénario en français](docs/fr.md) · [SQL Server reporting](database/stored_procedures/review.sql)

**An invoice balances. Can the French AP team release it to the group ERP?** Open AP-102. Every financial check passes, but the warehouse has recorded only three of the five units billed. The middleware keeps the document on hold and creates no ERP message.

This portfolio case study follows a French accounts payable team working with a corporate finance team in Canada or the US. The local team needs the source document, invoice lines and VAT details in French or English. Group finance needs a consistent supplier key, transaction currency and evidence of what the ERP received.

## Python middleware

Start with [the orchestration code](middleware/orchestration.py). Each source package gets its own database transaction. The worker preserves the original XML, creates a canonical record, runs financial and purchasing controls, and writes an ERP message only for eligible invoices. Dispatch can resume independently after a lost acknowledgement.

```mermaid
flowchart TD
    S["Document service fixture"] --> A
    subgraph MW["Python integration middleware"]
        A["Capture version and XML"] --> B["Extract canonical invoice"]
        B --> C["Reconcile VAT, lines and totals"]
        C --> D{"Supplier and PO checks pass with complete financial evidence?"}
        D -->|Yes| E["Prepare ERP outbox message"]
        D -->|No| F["Record hold reason"]
        E --> G["Dispatch by business key"]
    end
    G --> R["Mock corporate ERP"]
    R -->|Acknowledgement| H[("Control database")]
    F --> H
    E --> H
    H -->|Read only| W["French and English workbench"]
```

### Run without the dashboard

From the repository root with Python 3.12, use a fresh database name. The first command evaluates ten envelopes. The second delivers the two eligible records. Repeat dispatch to verify the mock receiver count stays at two.

```sh
python3 -m middleware --db data/batch.sqlite import samples/intake.json
python3 -m middleware --db data/batch.sqlite dispatch
```

Inspect these exact records with `python3 -m workbench --db data/batch.sqlite`. On Windows replace `python3` with `py -3.12`. See [the worker guide](middleware/README.md) for module responsibilities, transaction boundaries and failure handling.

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

## Review interface

![Bilingual AP workbench showing the source queue, invoice lines, charges, allowances, two VAT groups and acknowledgement history](docs/dashboard.png)

The [workbench API](workbench/server.py) reads the [control database](database/schema/control.sql) through a read-only connection. Docker Compose builds separate worker and dashboard images. The worker exits after initialization. The dashboard mounts the shared volume read-only and exposes the worklist on loopback. Acknowledgement confirms receipt only. Posting and payment remain outside this application.

## Evidence and limits

- Run `python3 -m unittest discover -s tests -v` for the control suite. CI also starts Docker and exercises language switching, document selection, missing data and outage behaviour in Chrome.
- Reproduce a [lost acknowledgement](docs/design.md#retry-an-acknowledgement) or inspect the [control mapping](docs/design.md#control-map).
- SQLite runs the demo. The [T-SQL procedure](database/stored_procedures/review.sql) is a proposed SQL Server reporting adapter. Validation against a SQL Server instance is pending.
- The implementation uses synthetic data, a local document adapter and a mock ERP. The XML fixtures use selected UBL elements. Full UBL validation, EN 16931 validation, French platform connectivity, tax determination and statutory reporting are outside scope. This project makes no regulatory certification claim.

Use only synthetic files on a local machine. The demonstration has no authentication or transport encryption.
