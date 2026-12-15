"""Receipt-verification CLI tests against the real testnet evidence."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from verify_receipts import collect_receipts, main, verify  # noqa: E402


def load(*names: str) -> dict:
    receipts: dict = {}
    for name in names:
        collect_receipts(json.loads((ROOT / name).read_text()), receipts)
    return receipts


class TestVerifyReceipts(unittest.TestCase):
    def test_first_proof_chain_valid(self):
        receipts = load("testnet-evidence/testnet-proof.json")
        self.assertGreaterEqual(len(receipts), 3)
        ok, lines = verify(receipts)
        self.assertTrue(ok, "\n".join(lines))

    def test_tamper_detected(self):
        receipts = load("testnet-evidence/testnet-proof.json")
        forged = copy.deepcopy(receipts)
        rejected = [s for s in sorted(forged) if not forged[s]["allowed"]]
        self.assertTrue(rejected)
        forged[rejected[0]]["allowed"] = True
        forged[rejected[0]]["reasons"] = []
        ok, _ = verify(forged)
        self.assertFalse(ok)

    def test_amount_tamper_detected(self):
        receipts = load("testnet-evidence/testnet-proof.json")
        forged = copy.deepcopy(receipts)
        forged[0]["total_cents"] = 1
        ok, _ = verify(forged)
        self.assertFalse(ok)

    def test_cli_exit_codes(self):
        self.assertEqual(
            main([str(ROOT / "testnet-evidence" / "testnet-proof.json")]), 0
        )
        self.assertEqual(
            main(
                [
                    "--tamper-demo",
                    str(ROOT / "testnet-evidence" / "testnet-proof.json"),
                ]
            ),
            0,
        )


if __name__ == "__main__":
    unittest.main()
