# TwoDoor — TypeScript ADK client (skeleton)

TypeScript client skeleton for TwoDoor, the agent authorization firewall on
Terminal 3 (T3N). See `../CONCEPT.md` and `../RESEARCH.md` for the concept
and the ADK research this is built against. `demo.py` in this directory is
the local Python performed-proof demo and is untouched; the TS project lives
alongside it in `app/` (`package.json`, `src/`, …).

**Status: LIVE-VERIFIED on T3N testnet 2026-12-15.** Quickstart auth,
org/agent provisioning (`src/provision.ts`), contract registration
(`src/register.ts`), and the full delegation/propose/revocation proof
(`src/testnet-proof.ts`) all executed against the testnet node; evidence
in `../testnet-evidence/`. Keys live only in `../.env` (mode 600,
gitignored) and are loaded via process environment.

## Pinned versions

Installed 2026-12-15, exact pins (no `^`/`~`) because the SDK ships
frequently with breaking changes in minor versions:

| Package | Version |
|---|---|
| `@terminal3/t3n-sdk` | **5.47.1** |
| `typescript` | 7.0.2 |
| `tsx` | 4.23.16 |
| `@types/node` | 26.6.12 |
| Node (local) | v24.22.1 |

## Setup

```sh
cd app
npm install
npm run typecheck        # tsc --noEmit, strict; must pass
npm run quickstart       # authenticate + print tenantDid (needs key, below)
```

## Env / key handling

- `T3N_API_KEY` is the Ethereum secp256k1 private key issued by the T3
  claim page. It signs the login challenge locally; it is never sent to the
  node.
- Read from `process.env` only (`src/env.ts`). Never written to any file,
  never logged; validation errors never echo the value.
- `.env.example` carries the placeholder only. `.env` is gitignored; loading
  it is your shell's job (the client does not read `.env` itself).
- With the key unset, `npm run quickstart` fails locally with a clear
  message, exit code 1, and **zero network calls** — the key is loaded
  before any SDK call. Verified locally; see `TYPECHECK-OUTPUT.txt`.
- The org-owned agent's opaque API key (`t3n_key_<id>.<secret>`, shown once
  at provisioning) is a different credential: `TwoDoorClient` takes it as an
  in-memory constructor option only. Where it gets stored is an open
  decision, deliberately not made in this skeleton.

## Source layout

- `src/env.ts` — key loading/validation (`MissingApiKeyError`,
  `InvalidApiKeyError`), address derivation via `eth_get_address`.
- `src/quickstart.ts` — `authenticateTenant()`: `setEnvironment("testnet")`
  → `resolveTrustAnchor("testnet")` → `loadWasmComponent()` →
  `new T3nClient({ baseUrl, wasmComponent, trustAnchor, handlers })` →
  `handshake()` → `authenticate(createEthAuthInput(address))`, returning
  `tenantDid = did.value` (never hand-derived). Importing the module runs
  nothing; executing it directly prints address + tenantDid.
- `src/twodoor-client.ts` — `TwoDoorClient` stubs wired to documented SDK
  calls, with `CallBundle {displayed, actual, nonce}`, `Decision`, `Receipt`
  and reason-code types mirroring `../src/twodoor/core.py`:
  - `registerContract({tail, version, wasm})` →
    `tenant.contracts.register(...)` → `{name, contract_id}`.
  - `grantProposeOnly({agentDid, …})` → `fanOutGrant` one row for
    `propose` → `client.updateMemberDelegation(...)` (read-merge-write).
  - `proposeBundle(bundle, {via})` → session `executeAndDecode` or
    stateless agent-key `invoke` (`POST /api/invoke`, `X-T3N-Api-Key`),
    same `{contract_id, contract_version, function_name, input}` wire shape;
    response shape-validated before it is returned as a `Decision`.
  - `revokeAll()` → `client.memberDelegationUpdate({grants: [], …})`.
  - `fetchReceipt(seq)` → `executeAndDecode` on `get-receipt`.
  - `provisionOrgAgent()` → always `NotYetWiredError` (metered flow +
    one-time agent apiKey handling need decisions first).

## Verified locally vs verified live

Verified locally (2026-12-15, see `TYPECHECK-OUTPUT.txt`):

- `npm run typecheck` passes under `strict` + `exactOptionalPropertyTypes`
  + `noUncheckedIndexedAccess` against the installed 5.47.1 `.d.ts`.
- No-key guard: clean failure message, exit 1, zero `fetch` calls
  (instrumented). Malformed key rejected without echoing the value.
- Importing `quickstart.ts` does not run it; every stub throws
  `NotYetWiredError` without its prerequisite.

Verified live on testnet (2026-12-15, `../testnet-evidence/`):

1. Quickstart auth end-to-end: tenantDid
   `did:t3n:5bc906a77329818a46cec97469b22aa3d55fd0b6`;
   `resolveTrustAnchor("testnet")` returns a VERIFIED anchor (signed
   trust manifest), not the unsafe opt-out. Balance read: 20,000 credits.
2. Org `did:t3n:dab0e3fd3842ed0bfeaa68e627705c634522f3af` + agent
   `did:t3n:10023583bf8a6213e4878f5b5de88339c940d7c6` provisioned; agent
   funded 500 credits from the tenant balance; one-time agent apiKey
   stored only in `../.env`.
3. Contract registered `z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor`
   contract_id 1299 v0.1.0; canonical name IS the grant/execute
   contract_id. Private map `twodoor`, readers/writers = contract only.
4. Propose-only grant works; ungranted `get-receipt` via agent key
   refused HTTP 403 (InvokeError/AGENT_EXECUTE_ERROR) before contract code.
5. Agent-key `propose`: legit allowed, hidden-drain + cap-split rejected
   with reason codes, zero new effects; owner receipt read chain-valid;
   `grants: []` revocation then agent `propose` refused HTTP 403.
   Tenant credits after all steps: 17,317.60.

## API-surface discrepancies (installed 5.47.1 types vs docs/research)

Installed types win; code is written against them.

1. **Environments.** The SDK package README lists only `sandbox` /
   `production`. Installed types: `Environment = "sandbox" | "testnet" |
   "production"`, `DEFAULT_ENVIRONMENT = "testnet"`, and
   `NODE_URLS.testnet === NODE_URLS.sandbox ===
   https://cn-api.sg.testnet.t3n.terminal3.io`. We use `"testnet"`.
2. **Trust anchor.** Research said `resolveTrustAnchor(env)` (required);
   the package README instead uses `fetchTrustedManifest(env)`. Both exist.
   `T3nClientConfig.trustAnchor` is indeed required (no unauthenticated
   default). `resolveTrustAnchor` returns `TrustAnchorOrUnsafe` — it may
   yield the explicit unsafe opt-out for unprovisioned environments —
   while `fetchTrustedManifest` never returns an unverified anchor. We use
   `resolveTrustAnchor` per research and flag the testnet result as
   pending verification; switching to `fetchTrustedManifest` is a one-line
   change if it succeeds for testnet.
3. **Handlers.** The package README passes only `EthSign`. Installed types
   also expose `createDefaultHandlers(baseUrl, trustAnchor)` supplying
   `MlKemPublicKey` + `Random`, and the client does not add defaults
   itself. We merge the defaults and override `EthSign` with
   `metamask_sign(address, undefined, key)`.
4. **Revocation path.** Research phrased revocation as
   `updateMemberDelegation` with `grants: []`. In the installed types,
   `updateMemberDelegation(grant | grant[], {discoverDids?})` is the
   read-merge-write grant helper (an empty array would merge nothing, not
   revoke); the full-document write is
   `memberDelegationUpdate({grants, discover_dids})`, and `grants: []`
   there is what revokes. `revokeAll()` uses the latter and carries
   `discover_dids` forward unless told to clear them.
5. **Contract ids.** `contracts.register({tail, version, wasm,
   source_hash?})` returns `{name, contract_id}` where `contract_id` is a
   number, while `BoundGrant.contract_id` and the execute/invoke wire shape
   take a string (canonical name, e.g. `z:<tid>:twodoor`). We store the
   returned `name` as the string contract id; confirm on first live run.
6. **Execute payload.** `executeAndDecode(payload: unknown, schema?)` is
   untyped in the SDK; the wire shape `{contract_id, contract_version,
   function_name, pii_did?, input}` is documented on `InvokeRequest`
   (re-exported from `@terminal3/t3n-client`), which we use as the payload
   type for both session and stateless paths. `invoke` itself is also a
   re-export from `@terminal3/t3n-client`; its options are
   `{baseUrl, apiKey | bearer, request, subjectToken?}` and it enforces
   https base URLs.
7. **Agent provisioning.** `createAgent(orgDid, name, {initialCredits?,
   …})` returns `{agentDid, apiKey, keyId, …}`; `fundAgent(agentDid,
   amount)` amounts are in base units, not whole credits. Not wired yet
   (see pending list).
