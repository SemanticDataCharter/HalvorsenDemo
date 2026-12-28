"""The Settlement Receipts held in settlement/: each names a record the generator still writes byte for byte, and verifies with nothing from the issuer."""
import hashlib
import json
import os
import sys

import pytest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "settlement"))
sys.path.insert(0, os.path.join(ROOT, "datagen"))
from entries import norm  # noqa: E402
INDEX = os.path.join(ROOT, "settlement", "index.json")
pytestmark = pytest.mark.skipif(not os.path.exists(INDEX), reason="no settlements issued yet (make settle)")


def entries():
    return json.load(open(INDEX, encoding="utf-8"))


def test_every_receipt_names_bytes_the_generator_still_writes(tmp_path):
    import subprocess
    env = dict(os.environ, HALVORSEN_IMPORT_DIR=str(tmp_path), HALVORSEN_ORDERS="52")
    subprocess.run([sys.executable, os.path.join(ROOT, "datagen", "generate_all.py")], check=True, env=env, capture_output=True)
    for e in map(norm, entries()):
        path = tmp_path.joinpath(*e["record_dir"].split("/")) / e["record_file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == e["record_sha256"], e["document_id"]
        receipt = json.load(open(os.path.join(ROOT, "settlement", "receipts", f"{e['receipt_id']}.json"), encoding="utf-8"))
        assert receipt["payload_hash"] == e["record_sha256"]
    settled = sorted(p.name for p in (tmp_path / "retailer" / "receipt_advice_header").glob("*-settled.xml"))
    permits = sum(1 for e in map(norm, entries()) if e["kind"] == "permit" and e["decision"] == "PERMIT" and e["model"] == "Receipt Advice Header")
    assert permits >= 1 and len(settled) == permits   # 4.2.0: the Receipt names the header record, and the settled record is a header
    for name in settled:
        xml = (tmp_path / "retailer" / "receipt_advice_header" / name).read_text(encoding="utf-8")
        assert "<current-state>OrderProcessing</current-state>" in xml and "urn:vsl:receipt:" in xml and "Kestrel Mercantile settlement agent" in xml
    torvale = [e for e in map(norm, entries()) if e["kind"] == "permit" and e["decision"] == "PERMIT" and e["model"] == "Torvale Order Header"]
    assert torvale and len(sorted((tmp_path / "halvorsen" / "torvale_order_header").glob("*-settled.xml"))) == len(torvale)
    for e in torvale:   # each in the state its Receipt reached, naming that Receipt; a chained one under its own name
        name = f"torvale_order_header-{e.get('settled_name') or e['document_id'].lower() + '-settled'}.xml"
        xml = (tmp_path / "halvorsen" / "torvale_order_header" / name).read_text(encoding="utf-8")
        assert f"<current-state>{e['target_state']}</current-state>" in xml and f"urn:vsl:receipt:{e['receipt_id']}" in xml and "Halvorsen Foods settlement agent" in xml


def test_every_receipt_verifies_offline_against_the_record_and_schema_bytes(tmp_path):
    import subprocess
    import verify_all
    env = dict(os.environ, HALVORSEN_IMPORT_DIR=str(tmp_path), HALVORSEN_ORDERS="52")
    subprocess.run([sys.executable, os.path.join(ROOT, "datagen", "generate_all.py")], check=True, env=env, capture_output=True)
    keys = verify_all.key_documents()
    for e in entries():
        r = verify_all.check(e, keys, import_root=str(tmp_path))
        assert r["payload_matches"] and r["schema_matches"], (e["receipt_id"], r)
        assert r["verified"], (e["receipt_id"], r["failures"])
        if e.get("previous_receipt_id"):   # chained: verified with the link to the Receipt before it
            assert r["chain"] == 2 and r["previous_receipt_id"] == e["previous_receipt_id"], r
        else:
            assert r["chain"] == 1, r
        if e["kind"] == "permit":
            assert r["decision"] == "PERMIT" and r["triggers"] == 2
        else:
            assert r["decision"] == "DENY"


def run_verify_all(import_root):
    import subprocess
    env = dict(os.environ, HALVORSEN_IMPORT_DIR=str(import_root))
    return subprocess.run([sys.executable, os.path.join(ROOT, "settlement", "verify_all.py")], env=env, capture_output=True, text=True)


def test_a_record_not_generated_yet_is_not_called_a_mismatch(tmp_path):
    out = run_verify_all(tmp_path)
    assert out.returncode == 1   # nothing was checked against a record, so it does not pass either
    assert "make generate" in out.stdout and "NO RECORD" in out.stdout
    assert "MISMATCH" not in out.stdout and "FAILED" not in out.stdout and "failed" not in out.stdout


def test_a_changed_record_still_fails(tmp_path):
    e = norm(entries()[0])
    path = tmp_path.joinpath(*e["record_dir"].split("/")) / e["record_file"]
    path.parent.mkdir(parents=True)
    path.write_bytes(b"<changed/>")
    out = run_verify_all(tmp_path)
    line = next(x for x in out.stdout.splitlines() if e["receipt_id"] in x)
    assert out.returncode == 1 and line.startswith("FAILED") and "payload MISMATCH" in line
