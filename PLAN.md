# Plan to 2026-12-24 22:59 WIB (T3 Build+Scale, 6 × $300)

## Constraints stated upfront
- Payout method/KYC not stated on program page; Lexa's DoraHacks already
  KYC'd (her statement). Prize is a $300 micro-grant if selected (6 slots,
  197 hackers at check) — a lottery, not income.
- No fees stated; testnet credits are free via claim page. No mainnet, no
  spending. AI-coding rules not stated on the page.
- **The gate:** every metered T3N call needs test credits; only the claim
  page (work-email sign-in) or the grant Typeform issues them. A
  self-generated key has zero credits. Nothing testnet-side moves until
  Lexa approves that identity step. Local work needs no key.

## Day by day
- **Dec 15 (done):** ADK research, concept selection, local policy engine
  + 7 executed tests + demo, CONCEPT/README/DEMO-SCRIPT/PLAN.
- **Dec 16 local work — DONE EARLY (2026-12-15, zero Lexa touches):**
  Rust port in `contract/` (zero external crates, in-tree SHA-256,
  canonical JSON byte-identical to Python): `cargo test` 12/12 pass
  (7 mirrored Python cases + hash-parity + 4 unit), legit-bundle hash
  `370e5207…a96a83` matches Python exactly. Attack corpus v1 in
  `corpus/`: 16/16 bundles reject with expected codes, no effects;
  full Python discovery 9 tests OK. TS ADK client in `app/`:
  `@terminal3/t3n-sdk` 5.47.1 pinned exact, strict typecheck pass,
  no-key guard fails cleanly with zero network calls, stubs throw
  NotYetWired until prerequisites exist. Root `.gitignore` added
  (node_modules, .env, target, pycache).
  *Still blocked on key for:* quickstart auth e2e, org/agent
  provisioning, contract register, delegation grant, testnet propose.
- **Dec 17 testnet phase — DONE EARLY (2026-12-15):** key claimed by Lexa
  (20,000 credits verified); quickstart auth e2e (tenantDid
  `did:t3n:5bc9…0b6`, trust anchor verified, not unsafe); org
  `did:t3n:dab0…f3af` + agent `did:t3n:1002…0d7c6` created, agent funded
  500 credits (agent key in `.env` only); WASM contract built
  (253,022 bytes) and registered `z:5bc9…0b6:twodoor` contract_id 1299
  v0.1.0 + private contract-only map; mandate stored; agent granted ONLY
  `propose`; live agent-key proof: legit allowed, hidden-drain and
  cap-split rejected with codes and zero new effects, ungranted
  `get-receipt` HTTP 403, owner receipt read chain-valid, `grants: []`
  revocation then `propose` HTTP 403. Evidence: `testnet-evidence/`
  (provision/register/testnet-proof JSON). Tenant credits
  20,000 -> 17,317.60. NOTE: revocation wiped pre-existing org profile
  grants too (full-document write); re-grant `propose` before the demo
  recording run.
- **Dec 18–19 — DONE EARLY (2026-12-15):** receipt verification CLI
  (`tools/verify_receipts.py`, hash-chain recompute + tamper demo, 4 new
  tests, 13 Python tests total); fresh live demo proof run (re-grant
  propose-only, legit seq 4, hidden-drain seq 5, cap-split seq 6,
  ungranted 403, 7-receipt audit, revocation 403; evidence
  `testnet-evidence/demo-proof.json`; tenant credits 15,325.60 after).
  Sealed-egress mock-vendor call deliberately skipped: contract imports
  no HTTP egress by design, and the receipt CLI is the stronger judging
  artifact.
- **Dec 20 — DONE EARLY (2026-12-15):** repo published public
  (github.com/Lexa499/twodoor, Lexa gas given), demo video produced
  (`video/twodoor-demo.mp4`, performed proof from the live transcript,
  not uploaded), DoraHacks submission text drafted EN + ID
  (`SUBMISSION-DRAFT.md`, awaiting Lexa approval).
- **Dec 21–22:** Submit early (needs Lexa gas: DoraHacks registration/
  submission on her GitHub-linked account). Buffer for platform faults.
- **Dec 23:** Polish only what judging sees; verify submission surface.
- **Dec 24 22:59 WIB:** deadline. Nothing first-time happens this day.

## Lexa manual touches (counted, capped)
1. **API-key identity step** — APPROVED by Lexa 2026-12-15 (Google claim
   with corpdrops@gmail.com, pseudonym name fields; key is an Ethereum
   private key the SDK needs in env, so she agreed to hand it to the
   Muse workspace as a locked env file, mode 600, gitignored). Claim
   runs separately from this local build work.
2. Repo publication approval — DONE 2026-12-15 (gas given, repo public).
3. DoraHacks registration/submission approval (one word: gas; account is
   her GitHub-linked, already-KYC'd one). **Only touch remaining.**
Total: **3 touches**, no codes/cards stacked, no phone-side building.
Demo video is produced Muse-side from the script; she only approves it.

## Risks
- Key gate delayed → testnet proof slips; local proof already executed, so
  the entry degrades gracefully but loses its strongest evidence. Mitigate:
  ask for the key decision Dec 15–16, not Dec 20.
- SDK churn (docs warn breaking changes land in minor versions): pin exact
  version once quickstart passes; record it in README.
- Agent credit burn: fund agent adequately first time; batch testnet calls.
- Crowd: 197 hackers; differentiation is the executed hidden-action
  rejection + receipts, not the vertical. Do not drift into vault/payroll.
