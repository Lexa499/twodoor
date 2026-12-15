# TwoDoor — the agent can ask. It cannot improvise.

**One line:** an authorization firewall for AI agents, enforced inside a
Terminal 3 TEE contract, that proves the action bundle an agent executes is
exactly — recursively, byte-for-byte — the action the human approved.

## The problem (serious, current, unsolved by the examples)
Every agent-authorization demo answers "may this agent call this function?"
Nobody answers the question that actually drains wallets: **"is the bundle
the agent is about to execute the same bundle the human was shown?"**

This is the display-vs-signed bug class from hardware-wallet security: one
review screen describes the headline action while accompanying actions sign
silently. For AI agents it is worse — the "review screen" is a chat message,
and a prompt-injected agent can describe a $50 invoice payment while the
actual call bundle also moves $900, changes the payout address, or exfiltrates
a sealed field to a second host. Function-level delegation (T3 member
delegation) stops *ungranted functions*; it does not compare *displayed
intent vs actual bundle*, cap nested sub-actions, or produce a receipt that
proves what was approved.

## Architecture (five layers)
1. **Mandate** (owner DID, stored in enclave): allowed kinds, targets/hosts,
   data fields, per-action cap, daily velocity cap, expiry, max nesting
   depth, max action count, revocation flag. Scoped, expiring, revocable —
   layered on top of T3 member delegation, not instead of it.
2. **Call-tree canonicalizer**: the agent proposes `{displayed, actual,
   nonce}`. The contract recursively flattens the actual tree (children get
   no free pass) and hashes canonical summaries of both sides.
3. **Policy engine** (Rust→WASM TEE contract on T3N testnet): identity check
   (`authenticated_did` = granted agent, `is_delegated` semantics),
   display-vs-actual hash equality, allowlists, caps, velocity, expiry,
   nonce replay, structural limits. Any violation → reject before any
   effect, with machine-readable reason codes.
4. **Sealed execution**: API keys / bank details live in the tenant secrets
   map; the contract injects them via placeholders on outbound HTTP to the
   one allowed host. The agent never sees a value — only a decision.
5. **Hash-chained receipts**: every proposal — allowed *and rejected* — is
   sealed into an audit chain (prev-hash linked, tamper-evident). The owner
   can later prove exactly what the agent tried, including the attack.

## Why it beats the crowd (197 hackers, builds private)
Official examples already occupy: yes/no vault, document scanner, flight
booking, payroll. A community MCP tool-gateway exists. TwoDoor does not
compete on vertical; it competes on the authorization semantics none of
them demonstrate: hidden-sub-action detection with an executed rejection.
The demo is a performed attack, not a feature tour: the injected agent's
$900 drain is refused inside the enclave and the receipt proves it.

## Judging mapping (T3 requirements)
- T3 DID agent identity: org-owned agent, key minted in TEE. ✔ (plan)
- Rust→WASM contract on T3N testnet controlling sensitive actions and
  rejecting unauthorized requests: the policy engine is that contract. ✔
- Scoped user delegation: member delegation grants `propose` only;
  mandate narrows it further; revocation = `grants: []` + mandate flag. ✔
- Agent acts only within bounds: caps/velocity/expiry/allowlists enforced
  in-enclave, recursively. ✔
- Auditable/verifiable actions: hash-chained receipts incl. rejections. ✔
- Repo + demo video + architecture docs: this workspace. ✔

## Concept candidates scored (1–5, higher better)
| Concept | Originality | Depth | Executed proof | 3-min demo | Buildable by Dec 24 | Future story | Total |
|---|---|---|---|---|---|---|---|
| **TwoDoor (display-vs-signed firewall)** | 5 | 5 | 5 | 5 | 4 | 5 | **29** |
| Confidential payroll w/ fraud checks | 2 (official example) | 4 | 4 | 4 | 3 | 4 | 21 |
| API-key credential broker / tool gateway | 2 (AgentGate exists) | 4 | 4 | 3 | 4 | 4 | 21 |
| Eligibility vault (age/income yes-no) | 1 (walkthrough clone) | 2 | 4 | 3 | 5 | 2 | 17 |

## Future beyond the grant (serious-builder story)
Mandate templates per vertical (payments, bookings, data access), an MCP
server so any agent framework gets TwoDoor by config, receipt verification
SDK for owners/auditors, and a public "attack corpus" of display-vs-signed
bundles the engine must reject — the security-research moat. Revenue shape:
per-agent mandate hosting for teams deploying agents that touch money.
