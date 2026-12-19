# Enterprise e-invoicing integration

[![Invoice controls](https://github.com/zinc1018/enterprise-e-invoicing-integration/actions/workflows/checks.yml/badge.svg)](https://github.com/zinc1018/enterprise-e-invoicing-integration/actions/workflows/checks.yml) · [Design and recovery drill](docs/design.md) · [Example XML](samples/INV-22.xml) · [Control tests](tests/test_lab.py)

**What happens when the warehouse receives six units, the supplier bills eight, and the invoice arithmetic is correct?** This accounts payable example holds the invoice for review. A separate delivery exercise shows how to retry a lost ERP acknowledgement without creating a duplicate inbox entry.

The reference application uses Python, SQLite and a read-only browser dashboard. All documents and purchase orders are synthetic. The XML uses a small subset of UBL elements. This is a matching and delivery demonstration. It makes no claim of French regulatory compliance or full UBL conformance.

![Invoice queue with a one-cent discrepancy selected](docs/dashboard.png)

## Run locally with Python

From the repository root with Python 3.12, run the command below. The application uses the standard library.

```sh
python3 app.py serve --seed
```

On Windows use `py -3.12 app.py serve --seed`. Open [the invoice queue](http://127.0.0.1:8090). Filter by **Review**, select **INV-24** and inspect the gross difference. Seeding runs only when the invoice table is empty. Press Ctrl+C to stop.

### Docker Compose alternative

```sh
docker compose up -d --build --wait
docker compose ps
```

Use the same URL. Stop with `docker compose down`. Docker stores records in a named volume separate from the Python demo's local data directory. Both use port 8090, so run one at a time.

## Five invoices, three exceptions

| Document | Declared gross | Decision | Evidence |
|---|---:|---|---|
| INV-21 | €1,500.00 | Delivered | Ten units billed, ordered and received |
| INV-22 | €4,080.00 | Review | Eight units billed, six received |
| INV-23 | €984.00 | Review | €205 billed per unit against €200 ordered |
| INV-24 | €1,020.01 | Review | €850 net plus €170 supplied tax |
| INV-25 | €237.60 | Delivered | Two units at €99 plus €39.60 tax |

The sample totals **€7,821.61**. The **€6,084.01** in review is the full face value of flagged invoices. The amount is not a loss estimate. Delivered means the local mock inbox acknowledged the message. No payment or journal posting occurs.

## From XML to acknowledgement

```mermaid
flowchart TD
    A["Synthetic XML files"] --> B["Parse and normalize"]
    B --> C["SQLite staging"]
    D["Purchase orders and receipts"] --> E{"Checks pass?"}
    C --> E
    E -->|No| F["Review queue"]
    E -->|Yes| G["Delivery queue"]
    G --> H["Mock ERP inbox"]
    H -->|Acknowledged| I["Delivered"]
    H -->|Acknowledgement lost| G
    F --> J["Read-only dashboard"]
    I --> J
    G --> J
```

- [invoice.py](invoice.py) checks the input structure and converts decimal amounts to integer cents.
- [ledger.py](ledger.py) stores each decision with a snapshot of its order. It distinguishes repeat imports from changed payloads and prevents a second successful match on the same PO.
- [app.py](app.py) exposes a local command line, [health probe](http://127.0.0.1:8090/health) and [JSON worklist](http://127.0.0.1:8090/api/invoices).

## Verify and explore

Run `python3 -m unittest discover -s tests -v` for the standard-library suite. GitHub Actions also starts the Docker service and runs [Chrome checks](tests/browser.py) against the seeded queue. The dashboard image is a browser capture of this synthetic example.

For a reproducible failure scenario, follow the [lost acknowledgement exercise](docs/design.md#recovery-drill). It takes the receiver through a successful write, a simulated timeout and two retries. The expected final inbox count is one.

Keep the demo on loopback. Use synthetic data only. See [known limits](docs/design.md#known-limits) before adapting any control.
