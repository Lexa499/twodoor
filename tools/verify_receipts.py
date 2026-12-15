#!/usr/bin/env python3
"""Verify TwoDoor's hash-chained audit receipts offline.

Reads receipt objects out of evidence JSON files (testnet-evidence/*.json),
recomputes every receipt hash from its canonical body, and checks the
prev_hash linkage from GENESIS. Any tampered field breaks the chain.

Usage:
  python3 tools/verify_receipts.py testnet-evidence/demo-proof.json
  python3 tools/verify_receipts.py testnet-evidence/*.json
  python3 tools/verify_receipts.py --tamper-demo testnet-evidence/demo-proof.json

Exit code 0 = chain valid, 1 = invalid / tamper detected.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

RECEIPT_FIELDS = {
    "seq", "ts", "agent_did", "allowed", "reasons", "total_cents",
    "displayed_hash", "actual_hash", "prev_hash", "hash",
}


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def receipt_hash(receipt: dict) -> str:
    body = {k: v for k, v in receipt.items() if k != "hash"}
    # The contract seals ts as an f64 (Python json: 1797317359.0); evidence
    # JSON round-trips it as an int, so restore the float before hashing.
    body["ts"] = float(body["ts"])
    return hashlib.sha256(canonical(body).encode()).hexdigest()


def collect_receipts(node, out: dict[int, dict]) -> None:
    """Recursively harvest receipt-shaped dicts, keyed by seq."""
    if isinstance(node, dict):
        if RECEIPT_FIELDS <= set(node) and isinstance(node.get("seq"), int):
            out[node["seq"]] = {k: node[k] for k in RECEIPT_FIELDS}
        for value in node.values():
            collect_receipts(value, out)
    elif isinstance(node, list):
        for item in node:
            collect_receipts(item, out)


def verify(receipts: dict[int, dict]) -> tuple[bool, list[str]]:
    lines: list[str] = []
    if not receipts:
        return False, ["no receipts found"]
    seqs = sorted(receipts)
    if seqs != list(range(seqs[-1] + 1)):
        lines.append(f"FAIL sequence gap: have {seqs}")
        return False, lines
    prev = "GENESIS"
    ok = True
    for seq in seqs:
        r = receipts[seq]
        verdict = "allowed" if r["allowed"] else "REJECTED"
        reasons = ",".join(r["reasons"]) if r["reasons"] else "-"
        link_ok = r["prev_hash"] == prev
        hash_ok = receipt_hash(r) == r["hash"]
        status = "ok" if (link_ok and hash_ok) else "BROKEN"
        if status == "BROKEN":
            ok = False
        lines.append(
            f"seq {seq:>2}  {verdict:<8} total=${r['total_cents'] / 100:>7.2f}  "
            f"hash={r['hash'][:16]}…  prev_link={'ok' if link_ok else 'FAIL'}  "
            f"hash_recompute={'ok' if hash_ok else 'FAIL'}  [{status}]  {reasons}"
        )
        prev = r["hash"]
    lines.append(
        f"CHAIN {'VALID' if ok else 'INVALID'}: {len(seqs)} receipts, "
        f"head={prev[:16]}…"
    )
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+", help="evidence JSON file(s)")
    ap.add_argument(
        "--tamper-demo",
        action="store_true",
        help="flip one field of a rejected receipt and show detection",
    )
    args = ap.parse_args(argv)

    receipts: dict[int, dict] = {}
    for name in args.files:
        collect_receipts(json.loads(Path(name).read_text()), receipts)

    ok, lines = verify(receipts)
    print("\n".join(lines))
    if not ok:
        return 1

    if args.tamper_demo:
        rejected = [s for s in sorted(receipts) if not receipts[s]["allowed"]]
        if not rejected:
            print("tamper demo: no rejected receipt to tamper with")
            return 1
        seq = rejected[0]
        forged = copy.deepcopy(receipts)
        # The attacker's edit: pretend the $950 drain was approved.
        forged[seq]["allowed"] = True
        forged[seq]["reasons"] = []
        print(f"\n-- tamper demo: seq {seq} edited allowed=false -> true, reasons erased --")
        ok2, lines2 = verify(forged)
        print("\n".join(lines2))
        print("TAMPER DETECTED" if not ok2 else "TAMPER NOT DETECTED (bug!)")
        return 0 if not ok2 else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
