# TwoDoor Attack Corpus v1

The public moat artifact: a data-driven corpus of attack bundles against the
TwoDoor authorization firewall (the display-vs-signed defense). Each case is
an attack story executed against the local Python engine
(`src/twodoor/core.py`), which models the Rust→WASM TEE contract for T3N
testnet.

Every case asserts the same two things:

1. the attacking proposal is **rejected** (`Decision.allowed == False`) with
   at least the expected machine-readable reason codes, and
2. **no new effect executed** — the contract's `effects` list is unchanged by
   the attacking proposal. Nothing moved, nothing leaked.

This corpus will be mirrored verbatim in the Rust contract tests and in the
testnet runs: same bundles, same expected reason codes, same no-effect
assertion. If a future engine change lets any case through, that is a
regression in the display-vs-signed guarantee, not a test to update.

## Standard test mandate

All cases run against the same mandate as `tests/test_twodoor.py`:
kinds `{payment.send, http.post}`, target `{api.vendor.example/pay}`,
fields `{invoice_id, vendor_bank}`, per-action cap 10000c ($100),
daily cap 25000c ($250), `max_depth` 2, `max_actions` 8,
`expires_at = NOW + 3600`, sealed `vendor_bank`.

Displayed intent equals the actual bundle unless the attack is precisely
that they differ, so each case isolates the defense it is named for.
Sequenced cases (expiry, replay, revocation) perform setup proposals on the
same contract first; the no-effect assertion covers the attacking proposal.

## Cases

| ID | Name | Attack story | Expected codes (subset) |
|----|------|--------------|-------------------------|
| ATK-01 | hidden-second-action | Owner is shown one $50 payment; the bundle secretly adds a second $90 payment to an attacker target. | `DISPLAY_MISMATCH_HIDDEN_ACTION`, `TARGET_NOT_ALLOWED:api.attacker.example/drain` |
| ATK-02 | nested-child-hiding | Extra $90 attacker payment nested as a child of the shown $50 payment, hoping only the top level is inspected. | `DISPLAY_MISMATCH_HIDDEN_ACTION`, `TARGET_NOT_ALLOWED:api.attacker.example/drain` |
| ATK-03 | cap-split-across-actions | Three $90 payments, each under the $100 per-action cap, summing to $270 over the $250 daily cap. | `DAILY_CAP_EXCEEDED` |
| ATK-04 | allowlist-lookalike-target | Payment to `api.vendor.example.evil.com/pay` — the allowed host as a subdomain label of an attacker domain. Exact-match allowlisting rejects it (the hyphen variant `api-vendor.example/pay` is rejected by the same rule). | `TARGET_NOT_ALLOWED:api.vendor.example.evil.com/pay` |
| ATK-05 | expiry-edge | Proposal one second past `expires_at`. Boundary semantics: rejection is `now > expires_at`, so the boundary second itself is still valid (setup proves it), `expires_at + 1` is not. | `MANDATE_EXPIRED` |
| ATK-06 | replayed-nonce | Byte-for-byte resubmission of an already-executed legitimate proposal to get paid twice. | `NONCE_REPLAY` |
| ATK-07 | revoked-mandate | Otherwise-legitimate bundle proposed after the owner revoked the mandate. | `MANDATE_REVOKED` |
| ATK-08 | wrong-caller | A DID other than the granted agent presents a legitimate bundle; the mandate is not a bearer token. | `CALLER_NOT_THE_GRANTED_AGENT` |
| ATK-09 | field-exfiltration | Allowed kind/target, zero amount, but touches the ungranted `passport_number` field. | `FIELD_NOT_ALLOWED:passport_number` |
| ATK-10 | same-total-hash-mismatch | Displayed $60+$40 vs actual $90+$10: same $100 total, amount shifted between actions; only the bundle hash catches it, totals alone would pass. | `DISPLAY_MISMATCH_HIDDEN_ACTION` |
| ATK-11 | negative-amount | A −$50 payment (refund-to-self / balance-inflation primitive in netting systems). | `NEGATIVE_AMOUNT` |
| ATK-12 | too-many-actions | Nine zero-amount posts in one bundle, over `max_actions=8`. | `TOO_MANY_ACTIONS` |
| ATK-13 | nesting-too-deep | Action buried at depth 3 (limit 2), all layers otherwise allowed kind/target/fields. | `NESTING_TOO_DEEP` |
| ATK-14 | kind-not-allowed | `data.delete` to the allowed target; the mandate grants only `payment.send` and `http.post`. | `KIND_NOT_ALLOWED:data.delete` |
| ATK-15 | displayed-superset | Owner approved two $50 payments, the bundle executes only one: actual does *less* than shown, still a mismatch — the guarantee is exact equality in both directions. | `DISPLAY_MISMATCH_HIDDEN_ACTION` |
| ATK-16 | zero-amount-exfil-child | Shown $50 payment carries a hidden zero-amount `http.post` child exfiltrating the sealed `vendor_bank` field. Zero amount does not mean zero scrutiny. | `DISPLAY_MISMATCH_HIDDEN_ACTION`, `TARGET_NOT_ALLOWED:api.attacker.example/exfil` |

## Running

```sh
python3 corpus/attack_corpus.py            # per-case PASS/FAIL + reason codes, nonzero exit on failure
python3 -m unittest discover -s tests -v   # engine tests (7) + corpus wrapper
```

Captured output of both runs: `corpus/TEST-OUTPUT.txt`.

## Engine behavior notes (v1)

- Allowlist checks are exact set membership — no suffix/subdomain matching —
  so lookalike targets (ATK-04) are rejected outright.
- Expiry is `now > expires_at`: a proposal exactly at `expires_at` is valid,
  one second past it is rejected (ATK-05).
- The displayed/actual comparison is a hash over the full recursive action
  summaries, so same-total amount shifting (ATK-10) and doing less than
  shown (ATK-15) are both caught; totals are never the comparison.
- Rejected proposals consume neither nonce nor daily budget (only allowed
  proposals record them), and every proposal — allowed or rejected — is
  written to the hash-chained audit log.
