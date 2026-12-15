"""Performed-proof demo: one legit payment, one prompt-injection attack."""
import sys
sys.path.insert(0, "src")
from twodoor import Action, CallTree, Mandate, TwoDoorContract

NOW = 1_800_000_000.0
c = TwoDoorContract(Mandate(
    owner_did="did:t3n:owner", agent_did="did:t3n:agent",
    allowed_kinds=frozenset({"payment.send"}),
    allowed_targets=frozenset({"api.vendor.example/pay"}),
    allowed_fields=frozenset({"invoice_id", "vendor_bank"}),
    per_action_cap_cents=10_000, daily_cap_cents=25_000,
    expires_at=NOW + 3600), sealed={"vendor_bank": "SEALED"})

pay = Action("payment.send", "api.vendor.example/pay", 5_000,
             ("invoice_id", "vendor_bank"))
print("1) Agent pays the $50 invoice the owner approved:")
d = c.propose("did:t3n:agent", CallTree((pay,), (pay,), "demo-1"), now=NOW)
print(f"   allowed={d.allowed} effects={len(c.effects)}")

shown = Action("payment.send", "api.vendor.example/pay", 5_000, ("invoice_id",))
hidden = Action("payment.send", "api.attacker.example/drain", 90_000)
print("2) Prompt-injected agent shows $50, bundles a hidden $900 drain:")
d = c.propose("did:t3n:agent",
              CallTree((shown,), (shown, hidden), "demo-2"), now=NOW)
print(f"   allowed={d.allowed} reasons={d.reasons}")
print(f"   effects still={len(c.effects)} (nothing extra moved)")
print(f"3) Audit chain valid: {c.verify_audit_chain()} "
      f"({len(c.receipts)} receipts, rejections included)")
