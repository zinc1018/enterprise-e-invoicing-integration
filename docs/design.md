# Design and failure recovery

## Control boundary

This project models one supplier, one line and one purchase order per invoice. The local file reader stands in for a document service. The invoice, order snapshot and decision live in SQLite. The ERP adapter writes a message to another table in the same file. The receiver commits separately so the exercise can reproduce the gap between a successful write and a missing acknowledgement.

| Boundary | Contract | Failure behaviour |
|---|---|---|
| File → parser | Up to 64 KiB of UTF-8 XML using the exact sample fields, namespaces and attributes | Reject the input list before staging if a document cannot be parsed |
| Parser → staging | Supplier ID and invoice number identify a record. Monetary values use integer EUR cents. | Same normalized values produce a replay. Changed values produce a conflict event and exit code 2. |
| Staging → queue | Exact quantity, price, net and gross checks, one successful allocation per order | Review items are excluded from dispatch |
| Queue → mock ERP | A stable supplier/invoice key and normalized JSON | A retry reuses the inbox row. Inconsistent receiver content stops dispatch. |
| Database → browser | Read-only GET requests to /api/invoices and /health | A database failure returns 503. The dashboard clears stale amounts. |

Each invoice and its first event commit together. The import command validates all files first, then commits per invoice. A database error can therefore leave a partially processed batch. Replaying the same files preserves existing decisions. SQLite serializes writers with BEGIN IMMEDIATE. A partial unique index enforces one allocated invoice per order. A review item can share the order but cannot consume it.

The event table stores a UTC time, action and key. It is editable by a database administrator. A conflict does not retain the rejected payload or revoke the original decision. Real workflows would need source retention, conflict resolution and an approval policy.

## Recovery drill

Use Python 3.12 from the repository root with a fresh drill database. Each command runs in a separate process.

```sh
python3 app.py --db data/drill.sqlite import samples/INV-21.xml
python3 app.py --db data/drill.sqlite dispatch --lose-ack
```

The second command intentionally exits with an error after the receiver commits. The invoice remains queued. Retry and inspect the inbox count.

```sh
python3 app.py --db data/drill.sqlite dispatch
python3 app.py --db data/drill.sqlite dispatch
python3 app.py --db data/drill.sqlite import samples/INV-21.xml
python3 app.py --db data/drill.sqlite serve --port 8091
```

Both delivery attempts should show one inbox row. Import should report Replay. Open [the drill dashboard](http://127.0.0.1:8091) and inspect the event sequence. The mock receiver supports unique keys. A real integration would require a comparable receiver contract or a reconciliation lookup before retry.

## Known limits

- The XML examples use a deliberately incomplete UBL vocabulary. They omit mandatory fields for full invoice exchange. The program performs no XSD, Schematron, tax-rate, signature or jurisdictional validation.
- Order and receipt fixtures live in ledger.py. Unit prices exclude tax. The only supported unit is EA. Discounts, charges, partial invoicing, credits and multiple currencies are outside scope.
- The UI displays recorded outcomes. It cannot correct, approve, pay or post invoices. The service has no login or TLS and is for loopback use with synthetic records only.
- The local inbox shares a failure domain with staging. A real deployment would need separate infrastructure, authorization, backups, monitoring, retention policies and load testing.
