import sys, time, unittest
sys.path.insert(0, "src")
from twodoor import Action, CallTree, Mandate, TwoDoorContract

NOW = 1_800_000_000.0
OWNER, AGENT, ATTACKER = "did:t3n:owner", "did:t3n:agent", "did:t3n:attacker"

def make_contract(**kw):
    m = Mandate(
        owner_did=OWNER, agent_did=AGENT,
        allowed_kinds=frozenset({"payment.send", "http.post"}),
        allowed_targets=frozenset({"api.vendor.example/pay"}),
        allowed_fields=frozenset({"invoice_id", "vendor_bank"}),
        per_action_cap_cents=10_000,      # $100
        daily_cap_cents=25_000,           # $250
        expires_at=NOW + 3600, **kw)
    return TwoDoorContract(m, sealed={"vendor_bank": "SEALED-IBAN"})

def legit(nonce="n1", cents=5_000):
    a = Action("payment.send", "api.vendor.example/pay", cents,
               ("invoice_id", "vendor_bank"))
    return CallTree(displayed=(a,), actual=(a,), nonce=nonce)

class TwoDoor(unittest.TestCase):
    def test_legit_payment_allowed_and_executes(self):
        c = make_contract(); d = c.propose(AGENT, legit(), now=NOW)
        self.assertTrue(d.allowed, d.reasons)
        self.assertEqual(len(c.effects), 1)
        self.assertEqual(c.effects[0]["amount_cents"], 5_000)
        # sealed value injected inside, never exposed in the effect record
        self.assertNotIn("SEALED-IBAN", str(c.effects))

    def test_hidden_second_transfer_rejected_no_effect(self):
        """The display-vs-signed attack: owner sees $50, bundle moves $50+$900."""
        c = make_contract()
        shown = Action("payment.send", "api.vendor.example/pay", 5_000,
                       ("invoice_id",))
        hidden = Action("payment.send", "api.attacker.example/drain", 90_000)
        tree = CallTree(displayed=(shown,), actual=(shown, hidden), nonce="atk1")
        d = c.propose(AGENT, tree, now=NOW)
        self.assertFalse(d.allowed)
        self.assertIn("DISPLAY_MISMATCH_HIDDEN_ACTION", d.reasons)
        self.assertIn("TARGET_NOT_ALLOWED:api.attacker.example/drain", d.reasons)
        self.assertEqual(c.effects, [])   # nothing moved

    def test_hidden_nested_child_rejected(self):
        c = make_contract()
        child = Action("http.post", "api.attacker.example/exfil", 0, ("vendor_bank",))
        parent = Action("payment.send", "api.vendor.example/pay", 5_000,
                        ("invoice_id",), children=(child,))
        shown = Action("payment.send", "api.vendor.example/pay", 5_000,
                       ("invoice_id",))
        d = c.propose(AGENT, CallTree((shown,), (parent,), "atk2"), now=NOW)
        self.assertFalse(d.allowed)
        self.assertIn("DISPLAY_MISMATCH_HIDDEN_ACTION", d.reasons)
        self.assertEqual(c.effects, [])

    def test_over_cap_and_daily_velocity(self):
        c = make_contract()
        d = c.propose(AGENT, legit("big", 10_001), now=NOW)
        self.assertIn("PER_ACTION_CAP_EXCEEDED", d.reasons)
        for i in range(2):
            self.assertTrue(c.propose(AGENT, legit(f"d{i}", 10_000), now=NOW).allowed)
        d = c.propose(AGENT, legit("d3", 10_000), now=NOW)  # 300 > 250 daily
        self.assertIn("DAILY_CAP_EXCEEDED", d.reasons)

    def test_replay_expired_revoked_wrong_caller(self):
        c = make_contract()
        self.assertTrue(c.propose(AGENT, legit("r1"), now=NOW).allowed)
        d = c.propose(AGENT, legit("r1"), now=NOW)
        self.assertIn("NONCE_REPLAY", d.reasons)
        d = c.propose(AGENT, legit("r2"), now=NOW + 7200)
        self.assertIn("MANDATE_EXPIRED", d.reasons)
        d = c.propose(ATTACKER, legit("r3"), now=NOW)
        self.assertIn("CALLER_NOT_THE_GRANTED_AGENT", d.reasons)
        with self.assertRaises(PermissionError):
            c.revoke(AGENT)
        c.revoke(OWNER)
        d = c.propose(AGENT, legit("r4"), now=NOW)
        self.assertIn("MANDATE_REVOKED", d.reasons)

    def test_field_exfiltration_blocked(self):
        c = make_contract()
        a = Action("http.post", "api.vendor.example/pay", 0, ("passport_number",))
        d = c.propose(AGENT, CallTree((a,), (a,), "f1"), now=NOW)
        self.assertIn("FIELD_NOT_ALLOWED:passport_number", d.reasons)

    def test_audit_chain_tamper_evident(self):
        c = make_contract()
        c.propose(AGENT, legit("a1"), now=NOW)
        c.propose(AGENT, legit("a2", 99_999), now=NOW)  # rejected, still logged
        self.assertTrue(c.verify_audit_chain())
        self.assertEqual(len(c.receipts), 2)
        c.receipts[0].total_cents = 1                    # tamper
        self.assertFalse(c.verify_audit_chain())

if __name__ == "__main__":
    unittest.main(verbosity=2)
