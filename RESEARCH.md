# T3 ADK research (primary sources, checked 2026-12-15)

## What the ADK actually is
- TypeScript/JavaScript client SDK (`@terminal3/t3n-sdk`) for building agent
  tenant apps on T3 Network (T3N): onboard a tenant identity, manage
  tenant-scoped data and TEE contracts, execute contracts inside T3N.
  https://docs.terminal3.io/developers/adk/overview/what-is-adk
- `T3nClient.authenticate()` signs in with an Ethereum wallet, opens an
  encrypted channel to the TEE node, returns `tenantDid` (never hand-derived).
- `tenant.maps.create()` — key-value maps under private `z:<tid>:…` prefix
  with per-map readers/writers rules.
- `tenant.contracts.register()` — uploads a Rust→WASM contract under a
  tenant-local name; new version at same tail = new `contract_id`.
- Invoke via `executeAndDecode()` / `execute()` with contract_id/version/
  function_name/input — same pattern for tenant, agent, or user caller.

## The API-key gate (the blocker)
- Quickstart step 1: get API key from the claim page, sign in, key + test
  credits issued instantly, no approval wait; key shown once.
  https://docs.terminal3.io/developers/adk/get-started/quickstart
- Claim page docs: "Sign in with your work email and your developer key plus
  test credits are issued instantly — fully self-serve."
  https://docs.terminal3.io/developers/adk/get-started/prerequisites/request-test-tokens
- A self-generated key starts with ZERO credits and cannot pay for metered
  steps (org/agent provisioning consumes credits); the claim-page key is
  the funded path. https://docs.terminal3.io/developers/agents/provision-org-agent
- Agent identity: org-owned agent gets a `did:t3n` DID + agent card hosted
  privately by T3N; agent's secp256k1 key is minted inside the TEE and never
  leaves it; agent authenticates statelessly with its own API key
  (`X-T3N-Api-Key`), shown once, unrecoverable. Agent balance starts at zero;
  fund it from the org/tenant balance (walkthrough funds 5 credits).
- The grant page's Typeform (t3n.typeform.com/agentgrant) did not render its
  questions to a public text fetch (returned generic Typeform marketing
  page). What it asks is therefore UNVERIFIED; it is an identity form and
  needs Lexa's explicit go-ahead. The docs' claim page may be the same gate
  in self-serve form (work-email sign-in) — also an identity step.

Conclusion: testnet deploy is NOT possible without the claim/form identity
step, because every metered call needs test credits that only the claim
path issues. Local contract logic + tests need no key.

## Delegation primitives (what judges will check we used)
- Member delegation: data owner grants an agent specific functions on a
  specific contract, scoped to specific hosts, via
  `member-delegation-update` / SDK `updateMemberDelegation` (read-merge-write;
  raw update replaces the whole document; `grants: []` revokes all).
  Grants expire after 90 days by default.
  https://docs.terminal3.io/developers/adk/get-started/member-delegation
- Authenticated ≠ authorized: agent DID proves identity; the owner's grant
  proves permission. Node refuses ungranted functions with 403
  `function_not_delegated` before contract code runs.
  https://docs.terminal3.io/developers/adk/get-started/walkthrough/invoke-contract
- Inside the contract, `tenant-context` gives `calling_user_did()`,
  `authenticated_did()`, `is_delegated()`. Key data by `calling_user_did`,
  never by a DID from input. `store`/`forget` refuse delegated calls.
  https://docs.terminal3.io/developers/adk/get-started/walkthrough/write-contract
- TEE contract = Rust crate → WASM component, WIT interface, imports only
  needed host capabilities (no `http` import = nothing can be sent anywhere).
  Logic in `logic.rs` runs under native `cargo test`.

## Crowd signal (official examples = taken concepts)
- Private customer vault with yes/no checks (the walkthrough itself).
- Private Doc Scanner: passport/payslip sealed, agent asks yes/no.
  https://docs.terminal3.io/developers/adk/use-cases/private-doc-scanner
- Flight booking via Duffel with sealed passport + per-host egress.
  https://docs.terminal3.io/developers/adk/use-cases/flight-booking
- Payroll agent (listed use case). Community: AgentGate MCP tool gateway.
=> A vault, doc scanner, flight/travel booking, payroll, or generic
   tool-gateway clone walks into a crowded room. Differentiation must come
   from the authorization *semantics*, not the vertical.
