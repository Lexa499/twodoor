# TwoDoor

**The agent can ask. It cannot improvise.**

TwoDoor is an authorization firewall for AI agents, enforced inside a
Terminal 3 (T3N) TEE contract. Function-level delegation answers "may this
agent call this function?" TwoDoor answers the question that actually
drains wallets: **is the action bundle the agent is about to execute
exactly the bundle the human approved — including every nested sub-action?**

A prompt-injected agent can describe a $50 invoice payment while its real
call bundle also moves $900 to an attacker. TwoDoor's enclave contract
recursively canonicalizes the actual bundle, compares it against the
displayed intent and the owner's mandate (allowlists, caps, velocity,
expiry, replay protection), and rejects anything hidden or out of bounds
*before* any effect — sealing the rejection into a hash-chained audit log.

## How it works
1. Owner stores a **mandate** + sealed secrets in the TEE contract and
   grants the agent exactly one function (`propose`) via T3 member delegation.
2. Agent proposes `{displayed, actual, nonce}`.
3. Contract verifies identity, display-vs-actual equality, and policy —
   recursively. Children get no free pass.
4. Only an exact, in-bounds match executes, with sealed values injected
   inside the enclave. The agent receives a decision + receipt, never a value.
5. Every proposal, allowed or rejected, joins a tamper-evident receipt chain.

## Run the local proof (no network, no key)
```bash
python3 -m unittest discover -s tests -v   # 13 tests (engine + corpus + receipt CLI)
python3 corpus/attack_corpus.py            # 16 attack bundles, all must reject
python3 app/demo.py                        # legit payment + rejected drain
cd contract && cargo test                  # Rust mirror: 12 tests, hash parity w/ Python
cd app && npm run typecheck                # TS ADK client, strict, SDK 5.47.1 pinned
```

## Verify the audit chain offline (no network, no key)
Every proposal — allowed and rejected — is sealed into a hash-chained
receipt log. Recompute every hash and prev-hash link from the evidence:
```bash
python3 tools/verify_receipts.py testnet-evidence/demo-proof.json
python3 tools/verify_receipts.py --tamper-demo testnet-evidence/demo-proof.json
# CHAIN VALID: 7 receipts … / edited receipt -> CHAIN INVALID, TAMPER DETECTED
```

## Re-run the live testnet proof (needs your own claimed key)
```bash
cd app && set -a && . ../.env && set +a   # T3N_API_KEY + T3N_AGENT_API_KEY
npx tsx src/demo-proof.ts
# re-grant propose-only -> legit allowed -> hidden drain rejected ->
# cap-split rejected -> ungranted 403 -> receipt audit -> revoke -> 403
```
Demo video: `video/twodoor-demo.mp4` (rebuild: `video/make_video.py`).

## Status (2026-12-15) — LIVE ON T3N TESTNET
Executed locally: Python policy engine (7 tests), attack corpus v1
(16/16 rejections, `corpus/`), Rust contract logic in `contract/`
(12/12 cargo tests; canonical-JSON hashes byte-identical to Python),
TypeScript ADK client in `app/` (`@terminal3/t3n-sdk` 5.47.1 pinned).

Executed on T3N testnet 2026-12-15 (evidence in `testnet-evidence/`):
tenant `did:t3n:5bc906a77329818a46cec97469b22aa3d55fd0b6` authenticated
(20,000 test credits); org `did:t3n:dab0e3fd3842ed0bfeaa68e627705c634522f3af`
+ org-owned agent `did:t3n:10023583bf8a6213e4878f5b5de88339c940d7c6`
provisioned and funded 500 credits; Rust->WASM contract registered as
`z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor` (contract_id 1299,
v0.1.0, 253,022 bytes); agent granted ONLY `propose`; live agent-key
proposals: legit $50 allowed (receipt seq 0, hash chain valid), hidden
$900 drain rejected (`DISPLAY_MISMATCH_HIDDEN_ACTION` + cap/target codes,
zero new effects), cap-split rejected (`DAILY_CAP_EXCEEDED`); ungranted
`get-receipt` refused by the node (HTTP 403); after `grants: []`
revocation the agent's `propose` is refused (HTTP 403). Credits:
20,000 -> 17,317.60 tenant-side (incl. 500 funded to the agent).

Second live run same day (`testnet-evidence/demo-proof.json`, transcript
alongside): re-granted `propose` only, agent topped up 1,000 credits;
legit $50 allowed (receipt seq 4), hidden $900 drain rejected (seq 5,
zero new effects), cap-split rejected (seq 6), ungranted function
HTTP 403, owner audit of all 7 receipts chain-valid, revocation then
`propose` HTTP 403. Tenant credits after: 15,325.60. The 7-receipt chain
verifies offline with `tools/verify_receipts.py` and tampering with a
rejected receipt is detected. Architecture: `CONCEPT.md`. Research:
`RESEARCH.md`. Plan: `PLAN.md`. Submission draft: `SUBMISSION-DRAFT.md`.
