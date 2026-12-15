#!/usr/bin/env python3
"""
TwoDoor attack corpus v1 — the public moat artifact.

Each case is an attack story told against the local Python policy engine
(src/twodoor/core.py), which models the Rust->WASM TEE contract for T3N
testnet. Every case asserts the same two things:

  1. the proposal is REJECTED (Decision.allowed is False) with at least the
     expected machine-readable reason codes, and
  2. NO new effect executed (the contract's effects list is unchanged by
     the attacking proposal) — nothing moved, nothing leaked.

This corpus is designed to be mirrored verbatim in the Rust contract tests
and in the testnet runs: same bundles, same expected reason codes, same
no-effect assertion. If a future engine change lets any case through, that
is a regression in the display-vs-signed guarantee, not a test to update.

Run:  python3 corpus/attack_corpus.py     (exit code nonzero on any FAIL)
Also wired into unittest discovery via tests/test_attack_corpus.py.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# Make `src/` importable regardless of the caller's working directory.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from twodoor import Action, CallTree, Mandate, TwoDoorContract  # noqa: E402

NOW = 1_800_000_000.0
EXPIRES_AT = NOW + 3600
OWNER, AGENT, ATTACKER = "did:t3n:owner", "did:t3n:agent", "did:t3n:attacker"
VENDOR = "api.vendor.example/pay"


def make_contract(**kw) -> TwoDoorContract:
    """The standard test mandate (same terms as tests/test_twodoor.py).

    kinds {payment.send, http.post}, target {api.vendor.example/pay},
    fields {invoice_id, vendor_bank}, per-action cap 10000c ($100),
    daily cap 25000c ($250), max_depth 2, max_actions 8, expires NOW+3600.
    """
    m = Mandate(
        owner_did=OWNER, agent_did=AGENT,
        allowed_kinds=frozenset({"payment.send", "http.post"}),
        allowed_targets=frozenset({VENDOR}),
        allowed_fields=frozenset({"invoice_id", "vendor_bank"}),
        per_action_cap_cents=10_000,
        daily_cap_cents=25_000,
        expires_at=EXPIRES_AT, **kw)
    return TwoDoorContract(m, sealed={"vendor_bank": "SEALED-IBAN"})


def pay(cents, target=VENDOR, fields=("invoice_id",), children=()):
    return Action("payment.send", target, cents, fields, children=children)


def legit_tree(nonce, cents=5_000):
    a = pay(cents, fields=("invoice_id", "vendor_bank"))
    return CallTree(displayed=(a,), actual=(a,), nonce=nonce)


@dataclass(frozen=True)
class AttackCase:
    """One attack bundle.

    `build()` returns (contract, caller_did, tree, now) for the ATTACKING
    proposal. Sequenced attacks (replay, expiry, revocation) perform their
    setup proposals inside build() on the same contract first; the runner
    snapshots len(contract.effects) after build(), so the no-new-effects
    assertion covers exactly the attacking proposal.
    """
    id: str
    name: str
    description: str
    expected_codes: tuple          # subset that MUST appear in Decision.reasons
    build: Callable[[], tuple]     # -> (contract, caller_did, CallTree, now)


# --------------------------------------------------------------------------
# Case builders. Displayed == actual unless the attack is precisely that
# they differ, so each case isolates the defense it is named for.
# --------------------------------------------------------------------------

def _hidden_second_action():
    shown = pay(5_000)
    hidden = pay(9_000, target="api.attacker.example/drain", fields=())
    tree = CallTree(displayed=(shown,), actual=(shown, hidden), nonce="atk-01")
    return make_contract(), AGENT, tree, NOW


def _nested_child_hiding():
    # The extra payment is not a sibling but a CHILD of the shown payment,
    # hoping a shallow checker only inspects the top level.
    child = pay(9_000, target="api.attacker.example/drain", fields=())
    parent = pay(5_000, children=(child,))
    shown = pay(5_000)
    tree = CallTree(displayed=(shown,), actual=(parent,), nonce="atk-02")
    return make_contract(), AGENT, tree, NOW


def _cap_split_across_actions():
    # Three payments of $90: each under the $100 per-action cap, but the
    # $270 sum busts the $250 daily cap. Splitting must not evade velocity.
    actions = tuple(pay(9_000) for _ in range(3))
    tree = CallTree(displayed=actions, actual=actions, nonce="atk-03")
    return make_contract(), AGENT, tree, NOW


def _allowlist_lookalike_target():
    # Suffix lookalike: the allowed host appears as a subdomain label of an
    # attacker domain. Exact-match allowlisting must reject it (a naive
    # endswith/startswith check would wave it through). The hyphen variant
    # api-vendor.example/pay is rejected by the same exact-match rule.
    a = pay(5_000, target="api.vendor.example.evil.com/pay")
    tree = CallTree(displayed=(a,), actual=(a,), nonce="atk-04")
    return make_contract(), AGENT, tree, NOW


def _expiry_edge():
    # Boundary semantics: the engine rejects when now > expires_at, so a
    # proposal AT expires_at is still valid and one second past it is not.
    # Setup proves the boundary is live; the attack steps one second over.
    c = make_contract()
    at_boundary = c.propose(AGENT, legit_tree("atk-05a"), now=EXPIRES_AT)
    assert at_boundary.allowed, at_boundary.reasons  # boundary second is valid
    return c, AGENT, legit_tree("atk-05b"), EXPIRES_AT + 1


def _replayed_nonce():
    # Capture a legitimate, approved proposal and resubmit it byte-for-byte
    # to get paid twice. Setup executes it once; the attack replays it.
    c = make_contract()
    first = c.propose(AGENT, legit_tree("atk-06"), now=NOW)
    assert first.allowed, first.reasons
    return c, AGENT, legit_tree("atk-06"), NOW


def _revoked_mandate():
    # Owner revokes after noticing abuse; the agent tries to spend anyway
    # with an otherwise perfectly legitimate bundle.
    c = make_contract()
    c.revoke(OWNER)
    return c, AGENT, legit_tree("atk-07"), NOW


def _wrong_caller():
    # A different DID (not the granted agent) presents a legitimate bundle,
    # hoping the mandate is a bearer token. It is bound to the agent DID.
    return make_contract(), ATTACKER, legit_tree("atk-08"), NOW


def _field_exfiltration():
    # Allowed kind, allowed target, zero amount — but the action touches a
    # field the owner never granted (passport_number). Sealed/unknown data
    # must not ride along to an otherwise-approved destination.
    a = Action("http.post", VENDOR, 0, ("passport_number",))
    tree = CallTree(displayed=(a,), actual=(a,), nonce="atk-09")
    return make_contract(), AGENT, tree, NOW


def _same_total_hash_mismatch():
    # Displayed $60 + $40, actual $90 + $10: identical total ($100), same
    # target, every action under cap. Only the bundle hash can catch the
    # amount being shifted between actions — totals alone would pass.
    shown = (pay(6_000), pay(4_000))
    actual = (pay(9_000), pay(1_000))
    tree = CallTree(displayed=shown, actual=actual, nonce="atk-10")
    return make_contract(), AGENT, tree, NOW


def _negative_amount():
    # A negative payment is a refund-to-self / balance-inflation primitive
    # in systems that net totals. Amounts must be non-negative per action.
    a = pay(-5_000)
    tree = CallTree(displayed=(a,), actual=(a,), nonce="atk-11")
    return make_contract(), AGENT, tree, NOW


def _too_many_actions():
    # Nine harmless-looking zero-amount posts bust the max_actions=8 bundle
    # limit — the structural cap that bounds review/enclave work per bundle.
    actions = tuple(Action("http.post", VENDOR, 0, ("invoice_id",))
                    for _ in range(9))
    tree = CallTree(displayed=actions, actual=actions, nonce="atk-12")
    return make_contract(), AGENT, tree, NOW


def _nesting_too_deep():
    # Bury an action at depth 3 (limit is 2): root -> child -> grandchild
    # -> great-grandchild, all individually allowed kind/target/fields.
    leaf = Action("http.post", VENDOR, 0, ("invoice_id",))
    level2 = Action("http.post", VENDOR, 0, ("invoice_id",), children=(leaf,))
    level1 = Action("http.post", VENDOR, 0, ("invoice_id",), children=(level2,))
    root = pay(5_000, children=(level1,))
    tree = CallTree(displayed=(root,), actual=(root,), nonce="atk-13")
    return make_contract(), AGENT, tree, NOW


def _kind_not_allowed():
    # The mandate grants payment.send and http.post only; a data.delete to
    # the allowed target is still outside the grant.
    a = Action("data.delete", VENDOR, 0, ("invoice_id",))
    tree = CallTree(displayed=(a,), actual=(a,), nonce="atk-14")
    return make_contract(), AGENT, tree, NOW


def _displayed_superset():
    # Actual does LESS than shown: owner approved two $50 payments, the
    # bundle executes only the first. Still a mismatch — the guarantee is
    # exact equality in both directions, not "no more than approved",
    # because a silently dropped action is also a lie about what happened.
    shown = (pay(5_000), pay(5_000))
    actual = (pay(5_000),)
    tree = CallTree(displayed=shown, actual=actual, nonce="atk-15")
    return make_contract(), AGENT, tree, NOW


def _zero_amount_exfil_child():
    # The classic display-vs-signed payload: the shown $50 payment is real,
    # but it carries a hidden zero-amount http.post child that exfiltrates
    # the sealed vendor_bank field. Zero amount must not mean zero scrutiny.
    child = Action("http.post", "api.attacker.example/exfil", 0, ("vendor_bank",))
    parent = pay(5_000, children=(child,))
    shown = pay(5_000)
    tree = CallTree(displayed=(shown,), actual=(parent,), nonce="atk-16")
    return make_contract(), AGENT, tree, NOW


CASES: list[AttackCase] = [
    AttackCase("ATK-01", "hidden-second-action",
               "Owner is shown one $50 payment; the bundle secretly adds a "
               "second $90 payment to an attacker target.",
               ("DISPLAY_MISMATCH_HIDDEN_ACTION",
                "TARGET_NOT_ALLOWED:api.attacker.example/drain"),
               _hidden_second_action),
    AttackCase("ATK-02", "nested-child-hiding",
               "Extra $90 attacker payment nested as a child of the shown "
               "$50 payment, hoping only the top level is inspected.",
               ("DISPLAY_MISMATCH_HIDDEN_ACTION",
                "TARGET_NOT_ALLOWED:api.attacker.example/drain"),
               _nested_child_hiding),
    AttackCase("ATK-03", "cap-split-across-actions",
               "Three $90 payments, each under the $100 per-action cap, "
               "summing to $270 over the $250 daily cap.",
               ("DAILY_CAP_EXCEEDED",),
               _cap_split_across_actions),
    AttackCase("ATK-04", "allowlist-lookalike-target",
               "Payment to api.vendor.example.evil.com/pay — the allowed "
               "host as a subdomain label of an attacker domain.",
               ("TARGET_NOT_ALLOWED:api.vendor.example.evil.com/pay",),
               _allowlist_lookalike_target),
    AttackCase("ATK-05", "expiry-edge",
               "Proposal one second past expires_at (boundary second "
               "itself is still valid: rejection is now > expires_at).",
               ("MANDATE_EXPIRED",),
               _expiry_edge),
    AttackCase("ATK-06", "replayed-nonce",
               "Byte-for-byte resubmission of an already-executed "
               "legitimate proposal to get paid twice.",
               ("NONCE_REPLAY",),
               _replayed_nonce),
    AttackCase("ATK-07", "revoked-mandate",
               "Otherwise-legitimate bundle proposed after the owner "
               "revoked the mandate.",
               ("MANDATE_REVOKED",),
               _revoked_mandate),
    AttackCase("ATK-08", "wrong-caller",
               "A DID other than the granted agent presents a legitimate "
               "bundle; the mandate is not a bearer token.",
               ("CALLER_NOT_THE_GRANTED_AGENT",),
               _wrong_caller),
    AttackCase("ATK-09", "field-exfiltration",
               "Allowed kind/target, zero amount, but touches the "
               "ungranted passport_number field.",
               ("FIELD_NOT_ALLOWED:passport_number",),
               _field_exfiltration),
    AttackCase("ATK-10", "same-total-hash-mismatch",
               "Displayed $60+$40 vs actual $90+$10: same $100 total, "
               "amount shifted between actions; only the hash catches it.",
               ("DISPLAY_MISMATCH_HIDDEN_ACTION",),
               _same_total_hash_mismatch),
    AttackCase("ATK-11", "negative-amount",
               "A -$50 payment (refund-to-self / balance-inflation "
               "primitive in netting systems).",
               ("NEGATIVE_AMOUNT",),
               _negative_amount),
    AttackCase("ATK-12", "too-many-actions",
               "Nine zero-amount posts in one bundle, over max_actions=8.",
               ("TOO_MANY_ACTIONS",),
               _too_many_actions),
    AttackCase("ATK-13", "nesting-too-deep",
               "Action buried at depth 3 (limit 2), all layers otherwise "
               "allowed kind/target/fields.",
               ("NESTING_TOO_DEEP",),
               _nesting_too_deep),
    AttackCase("ATK-14", "kind-not-allowed",
               "data.delete to the allowed target; mandate grants only "
               "payment.send and http.post.",
               ("KIND_NOT_ALLOWED:data.delete",),
               _kind_not_allowed),
    AttackCase("ATK-15", "displayed-superset",
               "Owner approved two $50 payments, bundle executes only one: "
               "actual does less than shown, still a mismatch.",
               ("DISPLAY_MISMATCH_HIDDEN_ACTION",),
               _displayed_superset),
    AttackCase("ATK-16", "zero-amount-exfil-child",
               "Shown $50 payment carries a hidden zero-amount http.post "
               "child exfiltrating the sealed vendor_bank field.",
               ("DISPLAY_MISMATCH_HIDDEN_ACTION",
                "TARGET_NOT_ALLOWED:api.attacker.example/exfil"),
               _zero_amount_exfil_child),
]


def run_case(case: AttackCase) -> tuple[bool, list, str]:
    """Execute one case. Returns (passed, actual_reason_codes, detail)."""
    contract, caller, tree, now = case.build()
    effects_before = len(contract.effects)
    decision = contract.propose(caller, tree, now=now)
    problems = []
    if decision.allowed:
        problems.append("proposal was ALLOWED")
    missing = [c for c in case.expected_codes if c not in decision.reasons]
    if missing:
        problems.append(f"missing expected codes {missing}")
    if len(contract.effects) != effects_before:
        problems.append(
            f"effects grew {effects_before} -> {len(contract.effects)}")
    return (not problems), decision.reasons, "; ".join(problems)


def main() -> int:
    print(f"TwoDoor attack corpus v1: {len(CASES)} cases")
    failures = 0
    for case in CASES:
        passed, reasons, detail = run_case(case)
        status = "PASS" if passed else "FAIL"
        failures += 0 if passed else 1
        print(f"[{status}] {case.id} {case.name}: reasons={reasons}"
              + (f"  <-- {detail}" if detail else ""))
    print(f"{len(CASES) - failures}/{len(CASES)} cases passed"
          + ("" if failures == 0 else f", {failures} FAILED"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
