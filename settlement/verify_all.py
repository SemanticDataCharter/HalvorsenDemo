#!/usr/bin/env python3
"""
Verify every Receipt in settlement/ with nothing from the issuer: the issuer's published key document as
saved here, the parties' key documents, the model's schema bytes in mediafiles/dmlib, and the record's
own bytes as the generator writes them.

    python settlement/verify_all.py            # after make generate

Prints one line per Receipt and exits non-zero if any fails, or if a record it names is not generated yet. This is what the demo page runs, and what
`make verify-settlements` runs.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "datagen"))
sys.path.insert(0, str(HERE))
from entries import held_receipts, norm  # noqa: E402
from shared import DMLIB, IMPORT_ROOT  # noqa: E402
from key_roles import key_roles  # noqa: E402
from sdcreceipt import verify, verify_chain  # noqa: E402


def key_documents():
    """``(issuer_keys, party_keys)``: the issuer's document as saved, and each party's, each in its own role (key_roles.py)."""
    return key_roles(HERE)


def expected_failures(receipt: dict, result) -> tuple[list, bool]:
    """A DENY Receipt attests a refusal and accepts no triggers, so its settlement can never be complete; every other check must pass."""
    deny = receipt.get("governance", {}).get("decision") == "DENY"
    failures = [f for f in result.failures if not (deny and getattr(f, "name", "") == "settlement.complete")]
    return [str(f) for f in failures], not failures


def check(entry: dict, keys: tuple, import_root: str = IMPORT_ROOT, dmlib: str = DMLIB) -> dict:
    entry = norm(entry)
    receipt = json.loads((HERE / "receipts" / f"{entry['receipt_id']}.json").read_text(encoding="utf-8"))
    issuer, parties = keys
    payload_path = Path(import_root).joinpath(*entry["record_dir"].split("/")) / entry["record_file"]
    payload = payload_path.read_bytes() if payload_path.exists() else None
    schema_path = Path(dmlib) / f"dm-{receipt['schema_ct_id']}.xsd"
    schema_hash = hashlib.sha256(schema_path.read_bytes()).hexdigest() if schema_path.exists() else None
    evidence = dict(issuer_keys=issuer, party_keys=parties if entry["decision"] == "PERMIT" else None, payload=payload)
    # a Receipt chained onto an earlier one is verified with every Receipt held: its previous_hash is followed to the head
    result = verify_chain(receipt, held=held_receipts(HERE), **evidence) if receipt.get("previous_hash") else verify(receipt, **evidence)
    links = sum(1 for c in result.checks if c.name.startswith("chain.link[") and c.name.endswith(" previous_hash"))
    failures, verified = expected_failures(receipt, result)
    return {
        "receipt_advice_id": entry["document_id"], "document_id": entry["document_id"], "model": entry["model"], "receipt_id": entry["receipt_id"], "decision": receipt["governance"]["decision"], "kind": entry["kind"],
        "verified": verified, "failures": failures, "record": dict(result.record) if hasattr(result, "record") and isinstance(result.record, dict) else str(getattr(result, "record", "")),
        "payload_present": payload is not None, "payload_matches": payload is not None and hashlib.sha256(payload).hexdigest() == receipt["payload_hash"],
        "schema_matches": schema_hash == receipt["schema_hash"], "triggers": len(receipt.get("settlement", {}).get("triggers", [])), "parties": receipt.get("settlement", {}).get("parties", []),
        "timestamp": receipt.get("timestamp", ""), "previous_receipt_id": entry.get("previous_receipt_id"), "chain": links + 1,
    }


def main() -> int:
    index_path = HERE / "index.json"
    if not index_path.exists():
        print("no settlements yet: run settlement/settle.py with an issuer token")
        return 0
    keys = key_documents()
    bad = absent = 0
    for entry in json.loads(index_path.read_text(encoding="utf-8")):
        r = check(entry, keys)
        ok = r["verified"] and r["payload_matches"] and r["schema_matches"]
        # the record is generated, not committed: absent is not the same as changed
        no_record = not r["payload_present"] and r["verified"] and r["schema_matches"]
        absent += no_record
        bad += not ok and not no_record
        word = "VERIFIED" if ok else "NO RECORD" if no_record else "FAILED"
        payload = "ok" if r["payload_matches"] else "MISMATCH" if r["payload_present"] else "absent"
        print(f"{word:<9} {r['receipt_advice_id']} {r['decision']:<6} receipt {r['receipt_id']} triggers {r['triggers']} payload {payload} schema {'ok' if r['schema_matches'] else 'MISMATCH'}"
              + (f" chain of {r['chain']}, after {r['previous_receipt_id']}" if r["chain"] > 1 else "")
              + (f"  {r['failures']}" if r["failures"] else ""))
    if bad:
        print(f"{bad} failed")
    if absent:
        print(f"{absent} not checked against a record: the records are not generated yet. Run `make generate`, then this again.")
    if not bad and not absent:
        print("every Receipt verifies against the record bytes and the schema bytes held here")
    return 1 if bad or absent else 0


if __name__ == "__main__":
    raise SystemExit(main())
