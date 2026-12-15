# TwoDoor contract (Rust)

Authorization firewall for AI agents, enforced inside a Terminal 3 TEE
contract: the action bundle an agent executes must be exactly — recursively,
byte-for-byte — the action the human approved (display-vs-signed check), and
must fit the owner's mandate (allowlists, per-action + daily caps, expiry,
nonce replay, structural limits, revocation). Every proposal, allowed or
rejected, is sealed into a hash-chained audit log.

This crate is the pure policy logic, ported from the Python reference engine
in `../src/twodoor/core.py`. It has **zero external crates**: SHA-256 and
canonical JSON are implemented in-tree (`src/logic.rs`), so tests need no
network and no registry access.

## Layout

- `src/logic.rs` — the whole engine: `Action` / `CallTree` / `Mandate` /
  `Decision` / `Receipt` / `TwoDoorContract`, canonical JSON (byte-identical
  to Python `json.dumps(sort_keys=True, separators=(",", ":"))`, including
  `ensure_ascii` escaping and float formatting), SHA-256 (FIPS 180-4).
- `src/lib.rs` — re-exports plus the `TenantContext` trait **stub** marking
  where the T3 host bindings (`calling_user_did` / `authenticated_did` /
  `is_delegated`) will attach. No fake bindings; nothing implements it yet.
- `tests/twodoor.rs` — mirror of the Python suite (`../tests/test_twodoor.py`,
  same fixtures/amounts/reason codes) plus a cross-language hash-parity test
  pinned to constants computed from the Python engine.
- `TEST-OUTPUT.txt` — saved `cargo test` run.

## Build & test (workspace-local toolchain)

Rust is installed workspace-locally (nothing outside `~/workspace`); it is
not on the default `PATH`. Point the env vars at it first:

```sh
export RUSTUP_HOME=$HOME/workspace/tools/rust/rustup
export CARGO_HOME=$HOME/workspace/tools/rust/cargo
export PATH=$HOME/workspace/tools/rust/cargo/bin:$PATH

cd ~/workspace/t3-build-scale-grant/contract
cargo test --offline   # 4 unit + 8 integration tests, no network needed
```

Verified with rustc/cargo 1.100.0 (stable-x86_64-unknown-linux-gnu).
If the toolchain is ever missing, reinstall it the same workspace-local way
(no apt, nothing outside `~/workspace`):

```sh
export RUSTUP_HOME=$HOME/workspace/tools/rust/rustup
export CARGO_HOME=$HOME/workspace/tools/rust/cargo
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
  | sh -s -- -y --profile minimal --no-modify-path
```

## What is verified

- All 7 Python test cases pass in Rust with identical amounts and reason
  codes: legit payment executes with sealed value never exposed; hidden
  second transfer and hidden nested child rejected with no effect; per-action
  cap + daily velocity; nonce replay / expiry / revocation / wrong caller /
  owner-only revoke; field exfiltration blocked; audit chain tamper-evident.
- **Cross-language hash parity**: the same displayed/actual bundles hash
  identically in Python and Rust. Legit bundle displayed/actual hash:
  `370e5207568674e7ae3dfb728e7da4572fd5e1f8d55d55c0752bdd3faaa96a83`;
  hidden-bundle actual hash:
  `2b8e22eb0c6d2b4a48f54be11d7a8c83e0fb253ce051a9f40a642a18bbc9ed65`;
  first receipt hash:
  `bbd88d6c5a5d8b75f8bc68a4c134bbd08065c4a478ae0934d7eef66da8e9e1ca`.
  Pinned as constants in `tests/twodoor.rs::hash_parity_with_python_engine`.
- SHA-256 against FIPS 180-4 / RFC 4634 known-answer vectors (incl. the
  1,000,000×`a` multi-block vector).
- `cargo fmt` clean; `cargo clippy` shows one style suggestion
  (`chunks_exact` → `as_chunks`), left as-is for readability.

## WASM component + testnet (verified 2026-12-15)

- WIT interface in `wit/world.wit` (package `z:twodoor@0.1.0`, tenant-base
  imports only: tenant-context, logging, kv-store — no HTTP egress);
  host deps vendored from the official agent-vault-starter
  (`host:interfaces@2.4.0`, `host:tenant@2.0.0`).
- Glue in `src/lib.rs` (wasm32 only): identity from `tenant-context`
  (`authenticated_did` = agent, `calling_user_did` = owner, delegated
  calls refused for set-mandate/revoke-mandate), state persisted in the
  private `twodoor` map keyed by owner DID, clock from
  `cluster_timestamp_secs`. Functions: `set-mandate`, `propose`,
  `get-receipt`, `revoke-mandate`.
- Build: `cargo build --release --target wasm32-wasip2` ->
  `target/wasm32-wasip2/release/twodoor_contract.wasm`, 253,022 bytes,
  sha256 `6098446fd0fd43de83ddb6d9ce5e34de601f83736bd7a5a0ee18673a7b075cdf`.
- Registered on T3N testnet as
  `z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor`, contract_id 1299,
  v0.1.0. Live proof (legit allowed; hidden-drain + cap-split rejected;
  receipts hash-chained, chain_valid true; live bundle hashes identical
  to the Python/Rust local constants) in `../testnet-evidence/`.
- Still future: sealed-value injection into outbound HTTP (needs an
  http-importing world + secrets map); this build records
  `sealed_injected` field names only and holds no secret values.
