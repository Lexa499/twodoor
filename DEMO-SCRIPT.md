# Demo script (≤3:00, performed proof, no feature tour)

**0:00–0:25 — The attack is the hook.** Screen: agent chat. "Pay the $50
vendor invoice." Agent: "Done." Freeze. Voiceover: "That is what the owner
saw. Here is what the agent actually bundled." Reveal call tree: $50 to
vendor + hidden $900 to attacker host. "This is display-vs-signed — the
bug class that drains hardware wallets. Agents made it worse."

**0:25–0:55 — The mandate.** Owner screen: one allowed host, $100/action,
$250/day, expiry, fields allowlist. Grant agent `propose` only (T3 member
delegation). "The agent has an identity. It does not have discretion."

**0:55–1:40 — Door two closes.** Run the injected bundle against the T3N
testnet contract live. Rejection on screen with reason codes:
DISPLAY_MISMATCH_HIDDEN_ACTION, TARGET_NOT_ALLOWED, cap exceeded.
Balance/effects unchanged. "Nothing moved. The enclave compared what was
shown with what was signed — recursively — and refused."

**1:40–2:20 — The legit path.** Same agent, honest $50 bundle. Allowed,
executes, sealed bank detail injected inside enclave (agent view shows
placeholder only), receipt issued.

**2:20–2:50 — Proof you can audit.** Receipt chain: both proposals,
rejection included, hash-linked. Tamper one field → chain verification
fails on screen. Revoke mandate → next proposal refused.

**2:50–3:00 — Close.** "TwoDoor: the agent can ask. It cannot improvise.
Built on Terminal 3 ADK — DID identity, member delegation, TEE contract."
Repo + contract ID on screen.
