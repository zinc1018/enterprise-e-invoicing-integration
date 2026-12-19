# Buyer-country routing

A group with headquarters in Europe, Canada or the United States may receive documents for multiple purchasing entities. The synthetic manifest explicitly identifies the buyer country. It is independent of the supplier identifier, XML currency, headquarters location and user interface language.

## Decisions

1. The source adapter requires a two-letter uppercase country code on every envelope. A missing or malformed value rejects the envelope. A well-formed but unknown code goes to review.
2. The worker stores the country and profile revision with the original receipt. Changing the country under an existing source ID and version records a source conflict. An unchanged replay preserves the previous decision.
3. The shared engine checks XML, duplicates, supplier mapping, order quantities, receipts, totals and VAT arithmetic. Earlier exceptions take precedence over a preview hold.
4. Only an enabled demo profile can enqueue a message. The worker verifies its revision and eligibility again before dispatch. A changed revision puts a pending message on hold. The ERP projection includes buyerCountry and profile.
5. The workbench displays country and profile separately from financial checks. Country selection narrows the totals. Status selection narrows the list within that country.

## What the examples prove

The French scenario exercises the full simulated path. The German, Dutch and Belgian scenarios reuse the same synthetic supplier and arithmetic to isolate routing as the variable. They use distinct purchase orders and invoice numbers. The percentages illustrate calculations only. No national tax rate or invoice mandate is inferred from them.

The demo assumes globally unique document references, group-wide PO numbers and a shared duplicate index. Country alone cannot identify a legal entity. A production rollout would need trusted entity identifiers, entity-scoped permissions and explicit decisions about supplier, PO and duplicate-key scope.

## Extending the reference

- Register a revision in [profiles.py](../middleware/profiles.py) with mock delivery disabled. Add a synthetic manifest entry and a matching test order.
- Add a format adapter where needed. Map into the shared canonical model and validate country-specific requirements against a separately reviewed specification. Preserve rule identifiers and outcomes.
- Test valid, incomplete and invalid inputs, changed source content, replay and downstream acknowledgement handling. Include a negative test showing that a balanced invoice can remain blocked.
- Treat live connectivity, national reporting, retention, access controls and any regulatory assessment as separate implementation work. Enabling a demo route only permits writes to the local mock inbox.

[Automated routing tests](../tests/test_profiles.py) · [Control map](design.md) · [Main guide](../README.md)
