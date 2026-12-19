# Inbound integration worker

The worker processes a finite batch. An operator or scheduler starts each run. No HTTP server, browser or external API account is needed.

| Stage | Module | Responsibility |
|---|---|---|
| Intake | [Document adapter](adapters/documents.py) | Read the release decision, version and bounded XML attachments from a manifest |
| Source control | [Ingestion](ingestion.py) | Compare fingerprints, retain original bytes and record conflicts |
| Mapping | [Extraction](extraction.py) and [canonical model](canonical.py) | Translate XML into a typed header, lines, adjustments and VAT breakdown |
| Financial controls | [Reconciliation](reconciliation.py) | Recalculate line values, taxable bases, VAT and gross totals |
| Purchase controls | [Validation](validation.py) and [reference adapter](adapters/reference.py) | Resolve suppliers, compare order and receipt evidence, and block incomplete results |
| Country routing | [Profiles](profiles.py) | Store the buyer profile revision, hold previews and check the route again before dispatch |
| Workflow | [Orchestration](orchestration.py) | Decide whether to hold a document or enqueue its ERP projection |
| Delivery | [ERP adapter](adapters/erp.py) and [exceptions](exceptions.py) | Map the target payload and distinguish lost acknowledgements from conflicting receiver content |
| Storage | [Persistence](persistence.py) and [schema](../database/schema/control.sql) | Commit the decision, supporting evidence and event history together |

## Operating commands

Run these commands from the repository root. The default database is `data/control-v3.sqlite`. Supply `--db PATH` before the subcommand for a different file.

- `python3 -m middleware import samples/intake.json` evaluates each document independently. Holds are business outcomes. A source conflict returns exit code 2 after processing the manifest.
- `python3 -m middleware dispatch` sends only Ready messages. A receiver conflict records a hold and allows the next message to proceed. Investigate holds in the workbench even after a successful batch command.
- `python3 -m middleware seed` loads and dispatches the demonstration batch only when the receipt table is empty. After an interrupted initialization, rerun import and dispatch explicitly.
- `python3 -m workbench` opens an existing store read-only. The original `python3 app.py serve --seed` command still launches the combined demo.

## Transaction boundaries

1. **Import.** One local write transaction covers each receipt through the outbox insert. An unexpected mapping error rolls back all writes for that receipt. Prior receipts stay committed.
2. **Receiver.** The mock ERP commits a message against a unique business key. It uses a separate transaction in the same SQLite file. There is no network delivery in this demo.
3. **Acknowledgement.** The worker records the receipt identifier after the receiver commits. A timeout in between leaves the message Ready. Retry with the identical key and payload to recover the existing acknowledgement.

Run the [failure drill](../docs/design.md#retry-an-acknowledgement) on a fresh store. [Boundary tests](../tests/test_middleware.py) cover rollback, mixed outcomes and command compatibility.

## Compose

```sh
docker compose up -d --build --wait
docker compose ps -a
docker compose run --rm --no-deps middleware import samples/intake.json
docker compose run --rm --no-deps middleware dispatch
docker compose down
```

The initial middleware job should exit with code 0. Review stays running at [localhost](http://127.0.0.1:8090). Reimporting the seed records 13 replay events. The named volume persists across restarts. The dashboard image has no middleware package and its data mount is read-only.
