# Inbound integration and control map

## Operating model

Each operating entity receives structured documents. The [buyer profile](profiles.md) controls eligibility for mock delivery. Local AP resolves missing evidence, supplier mappings and receipt discrepancies. Group finance consumes a consistent record for each transfer. Headquarters location does not change the invoice currency. This example neither converts amounts nor infers tax treatment from geography.

## Control map

| Business concern | Implementation and evidence | Boundary |
|---|---|---|
| Document release | [Manifest adapter](../middleware/adapters/documents.py) checks buyer country, source ID, version, release flag and attachment count. | A fixture represents the document service. No live credentials or endpoints. |
| Source integrity | Receipt and original bytes commit together. SHA-256 fingerprints distinguish exact retries from changed content. | The workbench exposes hashes, never the source bytes. |
| Structured extraction | [XML adapter](../middleware/extraction.py) stores a canonical header with repeating lines, adjustment records and VAT groups. | Selected UBL vocabulary only. Unsupported document shapes require a separate mapping. |
| Supplier identity | A synthetic local identifier resolves to a group vendor code. | An unmapped supplier stays held. No live registry lookup. |
| Financial evidence | Independently evaluate lines, net, VAT groups and gross. | PASS, FAIL and MISSING remain separate. Missing values cannot satisfy a control. |
| Purchase controls | Compare vendor, PO, currency, line set, unit price, ordered units and received units. Store the order evidence used for the decision. | Single full allocation per PO. Non-PO items and credits go to review. |
| Business duplicate | Supplier, document type, number and issue date form a second identity across source versions and systems. | A changed amount on the same business key still needs review. |
| ERP handoff | An eligible record and its [target projection](../middleware/adapters/erp.py) enter the database in one transaction. | The mock receiver commits separately. It supplies an acknowledgement identifier only. |
| Workbench | [Browser](../workbench/index.html) switches English/French labels without changing the selected source. | No manual approval or posting operation. |
| Corporate reporting | [T-SQL projection](../database/stored_procedures/review.sql) reads an API snapshot, returns header and line sets and groups acknowledgements by buyer country and currency. | Optional design example. The runnable store is SQLite. |

## Storage and recovery

The stable source reference combines the document ID and version. The receipt digest includes the buyer country, release flag and ordered file hashes. Unchanged input records a replay. Changed input records a source conflict and suspends any pending transfer. A prior acknowledgement is retained. The conflicting bytes are not substituted for the original. A release change requires a new version. Review holds are terminal in this exercise.

The file adapter accepts one to 100 envelopes. Each can name up to four local XML files of at most 64 KiB each. Invalid manifest data and unreadable files stop the command. Earlier envelopes stay committed. Unsupported XML becomes a hold. SQLite serializes writes. A concurrent receiver commit cannot be undone by changing the local status. Investigate acknowledgement gaps against the receiver before a manual correction.

## Financial example

AP-101 contains two lines. All monetary values in the API use integer minor units. Rates use basis points. The demo rounds VAT once per group to the nearest cent, half up.

| Group | Lines | Change | Taxable | VAT |
|---|---:|---:|---:|---:|
| 20% | €100 | €10 charge | €110 | €22 |
| 10% | €80 | €5 allowance | €75 | €7.50 |

Net is €185. Gross is €214.50. Moving one cent between the VAT groups would leave the total unchanged. The [group-level test](../tests/test_lab.py) verifies this still fails. These are sample calculation rules. Production tax validation would require a separately governed profile.

## Retry an acknowledgement

Run from the root using a fresh database name. The first dispatch deliberately exits with an error after the mock receiver commits one message.

```sh
python3 -m middleware --db data/drill.sqlite import samples/intake.json
python3 -m middleware --db data/drill.sqlite dispatch --lose-ack
```

Retry the pending batch twice, then replay the source manifest.

```sh
python3 -m middleware --db data/drill.sqlite dispatch
python3 -m middleware --db data/drill.sqlite dispatch
python3 -m middleware --db data/drill.sqlite import samples/intake.json
python3 -m workbench --db data/drill.sqlite --port 8091
```

Both successful dispatch commands report two receiver records. All 13 documents report Replay. Inspect [the drill](http://127.0.0.1:8091) for the lost acknowledgement and subsequent receipt on AP-101. The mock receiver accepts a repeated key only when the payload matches. A real ERP would need an equivalent contract or a reconciliation lookup.

## SQL Server reporting contract

Deploy the optional procedure in a disposable SQL Server database with OPENJSON support. Bind the JSON returned by GET /api/invoices as the single Unicode parameter. On a clean seed, expect 13 header rows, 13 line rows including the duplicate candidate, and separate acknowledged amounts of EUR 214.50 and CAD 120.00. The raw queue is a document log, so summing its gross column would double count some invoices.

## Deployment limits

The sample supports two-decimal EUR, CAD and USD amounts, whole units and simple document adjustments. No FX translation, line-level allowances, partial allocations, external document rendering, outbound issuance or live posting is implemented. The receiver and staging share a database. The audit history is mutable. A real rollout requires independent storage, user access controls, protected retention, secure transport, monitoring and validation against an approved exchange profile.
