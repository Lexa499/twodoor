"""
TwoDoor core policy engine.

Local, executable model of the Rust->WASM TEE contract that will run on T3N
testnet. The contract boundary is deliberate:

- The OWNER (data owner DID) stores a Mandate and sealed secrets.
- The AGENT (separate DID) may only *propose* an action bundle.
- The contract independently re-derives what the bundle actually does
  (recursively, including nested sub-actions) and compares it against
  (a) what the agent claimed the owner would see ("displayed intent"), and
  (b) the owner's mandate.
- Only an exact match executes. Anything hidden, extra, over-cap, expired,
  replayed, or after revocation is rejected BEFORE any effect, and the
  rejection itself is written to a hash-chained audit log.

This is the display-vs-signed bug class, turned into a product: what the
human approved must be byte-for-byte what the agent is allowed to do.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field, asdict
from typing import Any


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


@dataclass(frozen=True)
class Action:
    """One concrete effect an agent wants: an outbound call or data access."""
    kind: str                 # e.g. "http.post", "data.read", "payment.send"
    target: str               # host or contract/function identifier
    amount_cents: int = 0     # money moved by this action, minor units
    fields: tuple = ()        # data field names this action touches/sends
    children: tuple = ()      # nested sub-actions (the hiding place)

    def flatten(self, depth: int = 0) -> list[tuple[int, "Action"]]:
        out = [(depth, self)]
        for c in self.children:
            out.extend(c.flatten(depth + 1))
        return out

    def summary(self) -> dict:
        """Human-facing canonical summary of EVERYTHING this action does."""
        return {
            "kind": self.kind,
            "target": self.target,
            "amount_cents": self.amount_cents,
            "fields": sorted(self.fields),
            "children": [c.summary() for c in self.children],
        }


@dataclass(frozen=True)
class CallTree:
    """What the agent proposes: the displayed intent + the actual bundle."""
    displayed: tuple          # tuple[Action] the owner was shown
    actual: tuple             # tuple[Action] that would really execute
    nonce: str

    def displayed_hash(self) -> str:
        return sha256_hex(canonical([a.summary() for a in self.displayed]))

    def actual_hash(self) -> str:
        return sha256_hex(canonical([a.summary() for a in self.actual]))


@dataclass
class Mandate:
    """Owner-granted, scoped, expiring, revocable authorization."""
    owner_did: str
    agent_did: str
    allowed_kinds: frozenset
    allowed_targets: frozenset
    allowed_fields: frozenset
    per_action_cap_cents: int
    daily_cap_cents: int
    expires_at: float
    max_depth: int = 2
    max_actions: int = 8
    revoked: bool = False


@dataclass
class Decision:
    allowed: bool
    reasons: list = field(default_factory=list)   # machine-readable codes
    total_cents: int = 0
    displayed_hash: str = ""
    actual_hash: str = ""


@dataclass
class Receipt:
    seq: int
    ts: float
    agent_did: str
    allowed: bool
    reasons: list
    total_cents: int
    displayed_hash: str
    actual_hash: str
    prev_hash: str
    hash: str = ""

    def seal(self) -> "Receipt":
        body = {k: v for k, v in asdict(self).items() if k != "hash"}
        self.hash = sha256_hex(canonical(body))
        return self


class TwoDoorContract:
    """
    Model of the TEE contract. In production this logic runs inside the
    enclave; sealed values (API keys, bank details) never leave it, and the
    agent only ever receives a Decision + Receipt.
    """

    def __init__(self, mandate: Mandate, sealed: dict | None = None):
        self.mandate = mandate
        self._sealed = sealed or {}          # never returned to the agent
        self._spent_by_day: dict[str, int] = {}
        self._seen_nonces: set[str] = set()
        self.receipts: list[Receipt] = []
        self.effects: list[dict] = []        # executed effects (proof of movement)

    # -- owner-only operations (contract rejects delegated calls) ----------
    def revoke(self, caller_did: str) -> None:
        if caller_did != self.mandate.owner_did:
            raise PermissionError("only the owner can revoke")
        self.mandate.revoked = True

    # -- the two doors ------------------------------------------------------
    def propose(self, caller_did: str, tree: CallTree,
                now: float | None = None) -> Decision:
        """Door 1: the agent asks. Door 2: the enclave verifies everything."""
        now = time.time() if now is None else now
        m = self.mandate
        reasons: list[str] = []

        flat = [pair for a in tree.actual for pair in a.flatten()]
        total = sum(a.amount_cents for _, a in flat)

        # Identity / delegation
        if caller_did != m.agent_did:
            reasons.append("CALLER_NOT_THE_GRANTED_AGENT")
        if m.revoked:
            reasons.append("MANDATE_REVOKED")
        if now > m.expires_at:
            reasons.append("MANDATE_EXPIRED")
        if tree.nonce in self._seen_nonces:
            reasons.append("NONCE_REPLAY")

        # Display-vs-signed: the actual bundle must be exactly what was shown.
        if tree.displayed_hash() != tree.actual_hash():
            reasons.append("DISPLAY_MISMATCH_HIDDEN_ACTION")

        # Structural limits
        if len(flat) > m.max_actions:
            reasons.append("TOO_MANY_ACTIONS")
        if any(depth > m.max_depth for depth, _ in flat):
            reasons.append("NESTING_TOO_DEEP")

        # Per-action policy, recursively (children get no free pass)
        for _, a in flat:
            if a.kind not in m.allowed_kinds:
                reasons.append(f"KIND_NOT_ALLOWED:{a.kind}")
            if a.target not in m.allowed_targets:
                reasons.append(f"TARGET_NOT_ALLOWED:{a.target}")
            for f in a.fields:
                if f not in m.allowed_fields:
                    reasons.append(f"FIELD_NOT_ALLOWED:{f}")
            if a.amount_cents > m.per_action_cap_cents:
                reasons.append("PER_ACTION_CAP_EXCEEDED")
            if a.amount_cents < 0:
                reasons.append("NEGATIVE_AMOUNT")

        # Velocity / daily cap
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        if self._spent_by_day.get(day, 0) + total > m.daily_cap_cents:
            reasons.append("DAILY_CAP_EXCEEDED")

        decision = Decision(
            allowed=not reasons,
            reasons=sorted(set(reasons)),
            total_cents=total,
            displayed_hash=tree.displayed_hash(),
            actual_hash=tree.actual_hash(),
        )
        self._record(caller_did, decision, now)

        if decision.allowed:
            self._seen_nonces.add(tree.nonce)
            self._spent_by_day[day] = self._spent_by_day.get(day, 0) + total
            for _, a in flat:
                self.effects.append({
                    "kind": a.kind, "target": a.target,
                    "amount_cents": a.amount_cents,
                    "fields": sorted(a.fields),
                    # sealed values are injected inside the enclave only;
                    # the agent sees placeholders, never the values.
                    "sealed_injected": [k for k in a.fields if k in self._sealed],
                })
        return decision

    def _record(self, agent_did: str, d: Decision, now: float) -> None:
        prev = self.receipts[-1].hash if self.receipts else "GENESIS"
        r = Receipt(
            seq=len(self.receipts), ts=now, agent_did=agent_did,
            allowed=d.allowed, reasons=d.reasons, total_cents=d.total_cents,
            displayed_hash=d.displayed_hash, actual_hash=d.actual_hash,
            prev_hash=prev,
        ).seal()
        self.receipts.append(r)

    def verify_audit_chain(self) -> bool:
        prev = "GENESIS"
        for r in self.receipts:
            if r.prev_hash != prev:
                return False
            body = {k: v for k, v in asdict(r).items() if k != "hash"}
            if sha256_hex(canonical(body)) != r.hash:
                return False
            prev = r.hash
        return True
