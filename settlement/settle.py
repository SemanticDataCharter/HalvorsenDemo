#!/usr/bin/env python3
"""
Settle the deduction on every receipt advice in the OrderProblem state, live, against the issuer.

    SDCRECEIPT_TOKEN=... python settlement/settle.py        # or the token in settlement/.token (gitignored)

For each retailer receipt advice whose state is OrderProblem the script writes the deduction notice
(the condition: the invoice, three percent, the pallets and the rule each failed), asks the issuer to
settle the transition OrderProblem to OrderProcessing between the two parties, has both parties sign
their triggers and submits them, and fetches the Receipt as it finally stands. The first record is
also asked to go straight to OrderDelivered, which governance refuses: the DENY Receipt is kept beside
the others. Everything lands under settlement/: the conditions, the Receipts, the issuer's responses,
the parties' key documents and the issuer's, and index.json naming which record each Receipt names by
its bytes. Nothing here runs at `make demo`; `settlement/settled.py` and the demo page read what this
wrote, and `settlement/verify_all.py` verifies it with nothing from the issuer.

One more Receipt settles the second retailer's profile: the supplier's record of Torvale Markets' first order,
read under the Torvale Order model, moves from OrderProcessing to OrderInTransit between Torvale and Halvorsen on
the condition that the order is released to transit under the profile it carries (its terms, its pack specification
version, its delivery window, and what the model's own schema requires). The Receipt names the Torvale model by its
schema bytes, so the verdict says which profile governed.

That order then goes on: the settled record the first Receipt produced (the order in OrderInTransit, its provenance naming
the Receipt) moves to OrderDelivered between the same two parties, and the Receipt for it names the first by
`previous_receipt_id`. The issuer puts the first Receipt's hash in the second's `previous_hash`, inside what it signs, so
the two are one chain: `verify --chain` follows it, and `settlement/verify_all.py` and the Settlements page check both
links. The payment documents are not chained: the Order workflow the models bind has no state an invoice, credit note
or remittance moves to that means paid.

Each Receipt costs the issuer's account 1,000 credits ($1.00). The parties' private keys stay in settlement/keys/
and are not committed; their key documents are.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "datagen"))
sys.path.insert(0, str(ROOT / "ubl"))
sys.path.insert(0, str(HERE))
from entries import norm  # noqa: E402
from invoice import IR  # noqa: E402
from order import TORVALE  # noqa: E402
from profiles import header_ct, requirements_of  # noqa: E402
from receipt_advice import KR  # noqa: E402
from records import load_records, tree  # noqa: E402
from shared import IMPORT_ROOT, LIBRARY_VERSION, model_ct  # noqa: E402
from sdcreceipt import issue  # noqa: E402
from sdcreceipt.party import generate_key, key_document, load_key_set, load_private_key, sign_trigger, write_private_key  # noqa: E402

ENDPOINT = os.environ.get("HALVORSEN_SETTLE_ENDPOINT", "https://sdcstudio.axius-sdc.com/api/v1/vsl/settle")
BASE = ENDPOINT.rsplit("/settle", 1)[0]
ORIGIN = ENDPOINT.split("/api/", 1)[0]
#: The two parties. The issuer fetches each party's key document over HTTPS when a trigger arrives, so the identifiers
#: must resolve: fictitious companies own no domain, so their documents are published on the company site under a path
#: for this demonstration. The verifier here takes the same documents from settlement/keys/ and never fetches them.
PARTIES = {"kestrel": "https://axius-sdc.com/vsl/parties/kestrel-mercantile/vsl-key.json", "halvorsen": "https://axius-sdc.com/vsl/parties/halvorsen-foods/vsl-key.json",
           "torvale": "https://axius-sdc.com/vsl/parties/torvale-markets/vsl-key.json"}
#: The settlement of the second retailer's profile: the supplier's record of Torvale's first order, released to transit under the profile it carries.
TORVALE_ORDER = "TV-PO-2026-000001"
DEDUCTION_PERCENT = Decimal("3")
KEYS = HERE / "keys"
CONDITIONS = HERE / "conditions"
RECEIPTS = HERE / "receipts"
RESPONSES = HERE / "responses"


def token() -> str:
    t = os.environ.get("SDCRECEIPT_TOKEN") or ((HERE / ".token").read_text().strip() if (HERE / ".token").exists() else "")
    if not t:
        raise SystemExit("no token: set SDCRECEIPT_TOKEN or write it to settlement/.token (gitignored)")
    return t


def party_keys() -> dict:
    """The parties' keys: generated on first use, the private key kept here and the key document beside it."""
    KEYS.mkdir(exist_ok=True)
    out = {}
    for name, key_id in PARTIES.items():
        pem = KEYS / f"{name}.pem"
        if not pem.exists():
            key = generate_key()
            write_private_key(key, pem)
            (KEYS / f"{name}-key.json").write_text(json.dumps(key_document(key, key_id), indent=2) + "\n")
            print(f"  generated {name}'s key for {key_id}")
        out[name] = (key_id, load_private_key(pem))
    return out


RETAILER = os.path.join(IMPORT_ROOT, "retailer")
SUPPLIER = os.path.join(IMPORT_ROOT, "halvorsen")


def problem_records() -> list[Path]:
    """The retailer's receipt advice header records in OrderProblem: the records the deduction Receipts name (PRD D2)."""
    files = sorted(glob.glob(os.path.join(RETAILER, "receipt_advice_header", "receipt_advice_header-*.xml")))
    return [Path(f) for f in files if "-settled" not in f and "<current-state>OrderProblem</current-state>" in Path(f).read_text(encoding="utf-8")]


def _name(path: Path, prefix: str) -> str:
    """The document's name as write_records wrote it: "receipt_advice_header-km-ra-2026-000005.xml" -> "km-ra-2026-000005"."""
    return path.name[len(prefix) + 1:-len(".xml")]


def invoice_for(receipt_id: str):
    """The retailer's invoice for a receipt advice, read from its records as the document it is."""
    for f in sorted(glob.glob(os.path.join(RETAILER, "invoice_header", "invoice_header-*.xml"))):
        if f">{receipt_id}<" in Path(f).read_text(encoding="utf-8"):
            return tree("Invoice", load_records(RETAILER, "Invoice", _name(Path(f), "invoice_header"))).get(*IR)
    return None


def deduction_notice(record_path: Path) -> dict:
    """The condition: what the retailer deducts, against which pallets and rules, on the facts of the receipt advice's records."""
    k = tree("Receipt Advice", load_records(RETAILER, "Receipt Advice", _name(record_path, "receipt_advice_header"))).get(*KR)
    receipt_id = k.leaf("Receipt Advice Document", "Receipt Advice ID")
    inv = invoice_for(receipt_id)
    payable = inv.leaf("Legal Monetary Total", "Payable Amount") if inv is not None else None
    amount = (Decimal(payable.magnitude) * DEDUCTION_PERCENT / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if payable else None
    pallets = []
    units = k.get("Receipt Shipment", "Received Handling Units")
    for n in range(1, 7):
        u = None if units is None else units.get(f"Received Handling Unit {n}", "Received Handling Unit")
        if u is None or u.leaf("Receiving Condition") != "Accepted with exception":
            continue
        pallets.append({
            "sscc": u.leaf("Transport Handling Unit ID"), "pallet_id": u.leaf("Pallet Identification", "Pallet ID"),
            "identifier_valid_to": u.leaf("Pallet Identification", "Date Range", "Date Range End"), "identifier_valid_on_receipt": u.leaf("Pallet ID Valid on Receipt"),
            "packed_to": u.leaf("Pack Specification Version"), "in_force_on_receipt": u.leaf("Pack Specification in Force"), "pack_specification_compliant": u.leaf("Pack Specification Compliant"),
            "received_on": u.leaf("Received Date"), "finding": u.leaf("Exception Description"),
        })
    return {
        "notice": "Deduction notice", "issued_by": "Kestrel Mercantile, Inc.", "to": "Halvorsen Foods, Inc.",
        "order_id": k.leaf("Order Reference", "Order ID"), "dispatch_id": k.leaf("Despatch Document Reference", "Document Reference", "Document Reference ID"),
        "receipt_id": receipt_id, "invoice_id": None if inv is None else inv.leaf("Invoice Document", "Invoice ID"),
        "received_on": k.leaf("Receipt Shipment", "Actual Delivery Date"),
        "deduction_percent": str(DEDUCTION_PERCENT), "deduction_amount": None if amount is None else {"magnitude": str(amount), "unit": payable.unit},
        "invoice_payable": None if payable is None else {"magnitude": payable.magnitude, "unit": payable.unit},
        "pallets": pallets,
        "resolution": "The deduction is agreed by both parties; the receipt advice moves from OrderProblem to OrderProcessing and the balance is paid against the invoice.",
    }


def _torvale(header_file: str):
    """The supplier's Torvale order, its header from ``header_file`` (the original or the settled one) and its lines."""
    return tree("Torvale Order", load_records(SUPPLIER, "Torvale Order", TORVALE_ORDER.lower(), header_file=header_file)).get(*TORVALE.root)


def release_notice(header_file: str) -> dict:
    """The condition on a Torvale order: released to transit under the profile the record carries, and what that profile requires."""
    t = _torvale(header_file)
    window = t.leaf("Torvale Order Requirements", "Torvale Delivery Window Days")
    return {
        "notice": "Release to transit", "issued_by": "Torvale Markets, Inc.", "to": "Halvorsen Foods, Inc.",
        "order_id": t.leaf("Order Document", "Order ID"), "issued_on": t.leaf("Order Document", "Issue Date"),
        "profile": {"model": "Torvale Order Header", "model_ct": header_ct(TORVALE),
                    "delivery_terms": t.leaf("Torvale Delivery Terms", "Torvale Delivery Terms Code"),
                    "pack_specification_version": t.leaf("Torvale Order Requirements", "Torvale Pack Specification Version"),
                    "delivery_window_days": {"magnitude": window.magnitude, "unit": window.unit},
                    "requires": requirements_of(TORVALE)},
        "resolution": "The order is released to transit under Torvale's profile as the record carries it; the order moves from OrderProcessing to OrderInTransit.",
    }


def delivery_notice(header_file: str, previous_receipt_id: str) -> dict:
    """The condition on the settled Torvale order: delivered under the profile it carries, after the release the previous Receipt attests."""
    t = _torvale(header_file)
    window = t.leaf("Torvale Order Requirements", "Torvale Delivery Window Days")
    return {
        "notice": "Delivery confirmed", "issued_by": "Torvale Markets, Inc.", "to": "Halvorsen Foods, Inc.",
        "order_id": t.leaf("Order Document", "Order ID"), "released_by_receipt": previous_receipt_id,
        "profile": {"model": "Torvale Order Header", "model_ct": header_ct(TORVALE),
                    "delivery_terms": t.leaf("Torvale Delivery Terms", "Torvale Delivery Terms Code"),
                    "delivery_window_days": {"magnitude": window.magnitude, "unit": window.unit}},
        "resolution": "Torvale confirms the order released to transit under its profile has been delivered; the order moves from OrderInTransit to OrderDelivered.",
    }


def settle_one(text: str, *, tok: str, kind: str, current_state: str, target: str, condition: dict, parties: list[str], keys: dict, label: str,
               previous_receipt_id: str = "", issuer_keys=None) -> dict | None:
    """One settlement, live: the Receipt as issued, both parties' triggers, the Receipt as it finally stands; None on a refusal the issuer explains."""
    try:
        response = issue.settle(text, endpoint=ENDPOINT, token=tok, current_state=current_state, target_state=target, condition=condition, parties=parties,
                                previous_receipt_id=previous_receipt_id)
    except issue.SettleError as exc:   # a refusal the issuer explains (INDETERMINATE, a bad state) is kept as text, not as a Receipt
        print(f"  {label} -> {target}: {exc}")
        (RESPONSES / f"{label}-{kind}-error.txt").write_text(str(exc) + "\n")
        return None
    receipt, envelope = issue.split_response(response)
    receipt_id = receipt["receipt_id"]
    decision = receipt["governance"]["decision"]
    settleable = bool(envelope.get("governance", {}).get("settleable", decision == "PERMIT"))
    (RESPONSES / f"{receipt_id}.json").write_text(json.dumps(envelope, indent=2) + "\n")
    (RECEIPTS / f"{receipt_id}.json").write_text(json.dumps(receipt, indent=2) + "\n")   # as issued, before any trigger
    if settleable:
        for kid, key in keys.values():
            post_json(f"{BASE}/trigger", sign_trigger(key, receipt, kid, issuer_keys=issuer_keys))   # sdcreceipt 4.7: signed only for a Receipt that verifies
        final = get_json(f"{BASE}/receipt/{receipt_id}")
        receipt = final.get("receipt", final) if isinstance(final, dict) else receipt
    (RECEIPTS / f"{receipt_id}.json").write_text(json.dumps(receipt, indent=2) + "\n")
    triggers = len(receipt.get("settlement", {}).get("triggers", []))
    print(f"  {label} -> {target}: {decision}{'' if settleable else ' (not settleable)'}, receipt {receipt_id}, {triggers} triggers, {envelope.get('wallet', {}).get('charged', '?')} charged")
    return {"kind": kind, "target_state": target, "receipt_id": receipt_id, "decision": decision, "settleable": settleable, "triggers": triggers,
            "settled_on": receipt.get("timestamp", "")[:10] or date.today().isoformat()}


def post_json(url: str, body: dict) -> dict:
    issue.check_endpoint(url, what="submit URL")
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"error: {exc.code} from {url}: {exc.read().decode('utf-8', errors='replace')[:600]}")


def get_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def records_are_current() -> None:
    """Refuse to issue on records generated under another data version: the generate step after this run rewrites them,
    and every Receipt issued on the old bytes would name bytes that no longer exist (8 December 2026: ten Receipts paid
    for twice that way). Regenerate first, then settle."""
    sample = sorted(glob.glob(os.path.join(RETAILER, "receipt_advice_header", "receipt_advice_header-*.xml")))[:1]
    if not sample:
        raise SystemExit("no receipt advice header records: run `make generate` first")
    if f":{LIBRARY_VERSION}<" not in Path(sample[0]).read_text(encoding="utf-8"):
        raise SystemExit(f"the records under {IMPORT_ROOT} were not generated at data version {LIBRARY_VERSION}: "
                         "run `make generate`, then settle; a Receipt names its record's bytes")


def main() -> int:
    records_are_current()
    tok = token()
    for d in (CONDITIONS, RECEIPTS, RESPONSES):
        d.mkdir(exist_ok=True)
    keys = party_keys()
    pair = {n: keys[n] for n in ("kestrel", "halvorsen")}
    parties = [kid for kid, _ in pair.values()]
    (HERE / "issuer-keys.json").write_text(json.dumps(get_json(f"{ORIGIN}/.well-known/sdcstudio-signing-keys.json"), indent=2) + "\n")
    issuer = load_key_set(json.loads((HERE / "issuer-keys.json").read_text(encoding="utf-8")))
    print(f"issuer {ORIGIN}: signing keys saved; parties {', '.join(kid for kid, _ in keys.values())}")
    index_path = HERE / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else []
    done = {(e["record_sha256"], e["kind"]) for e in index}   # a rerun picks up where it stopped; a Receipt already held is not bought twice
    records = problem_records()
    print(f"{len(records)} receipt advices in OrderProblem, {len(index)} Receipts already held")
    for i, path in enumerate(records):
        text = path.read_text(encoding="utf-8")
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        condition = deduction_notice(path)
        rid = condition["receipt_id"]
        (CONDITIONS / f"{rid}.json").write_text(json.dumps(condition, indent=2) + "\n")
        asks = [("permit", "OrderProcessing")] + ([("deny", "OrderDelivered")] if i == 0 else [])
        for kind, target in asks:
            if (sha, kind) in done:
                continue
            got = settle_one(text, tok=tok, kind=kind, current_state="OrderProblem", target=target, condition=condition, parties=parties, keys=pair, label=rid, issuer_keys=issuer)
            if got is None:
                continue
            index.append({"receipt_advice_id": rid, "order_id": condition["order_id"], "invoice_id": condition["invoice_id"], "record_file": path.name, "record_sha256": sha,
                          "condition_file": f"conditions/{rid}.json", **got})
            index_path.write_text(json.dumps(index, indent=2) + "\n")
    # the second retailer's profile: one Receipt naming the Torvale Order model
    tpath = Path(SUPPLIER) / "torvale_order_header" / f"torvale_order_header-{TORVALE_ORDER.lower()}.xml"
    if tpath.exists():
        text = tpath.read_text(encoding="utf-8")
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if (sha, "permit") not in done:
            condition = release_notice(tpath.name)
            (CONDITIONS / f"{TORVALE_ORDER}.json").write_text(json.dumps(condition, indent=2) + "\n")
            tpair = {n: keys[n] for n in ("torvale", "halvorsen")}
            got = settle_one(text, tok=tok, kind="permit", current_state="OrderProcessing", target="OrderInTransit", condition=condition, parties=[kid for kid, _ in tpair.values()], keys=tpair, label=TORVALE_ORDER, issuer_keys=issuer)
            if got is not None:
                index.append({"document_id": TORVALE_ORDER, "model_ct": header_ct(TORVALE), "model": "Torvale Order Header", "record_dir": "halvorsen/torvale_order_header", "from_state": "OrderProcessing",
                              "order_id": TORVALE_ORDER, "invoice_id": None, "record_file": tpath.name, "record_sha256": sha, "condition_file": f"conditions/{TORVALE_ORDER}.json", **got})
                index_path.write_text(json.dumps(index, indent=2) + "\n")
    else:
        print(f"  no {tpath.name} under {IMPORT_ROOT}: run the generator first for the Torvale settlement")
    # the same order, delivered: chained onto the release Receipt, settling the record that Receipt produced
    released = next((e for e in index if e.get("document_id") == TORVALE_ORDER and e.get("target_state") == "OrderInTransit" and e.get("decision") == "PERMIT"), None)
    spath = Path(SUPPLIER) / "torvale_order_header" / f"torvale_order_header-{TORVALE_ORDER.lower()}-settled.xml"
    if released and spath.exists():
        text = spath.read_text(encoding="utf-8")
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if (sha, "permit") not in done:
            condition = delivery_notice(spath.name, released["receipt_id"])
            (CONDITIONS / f"{TORVALE_ORDER}-delivered.json").write_text(json.dumps(condition, indent=2) + "\n")
            tpair = {n: keys[n] for n in ("torvale", "halvorsen")}
            got = settle_one(text, tok=tok, kind="permit", current_state="OrderInTransit", target="OrderDelivered", condition=condition,
                             parties=[kid for kid, _ in tpair.values()], keys=tpair, label=f"{TORVALE_ORDER}-delivered", previous_receipt_id=released["receipt_id"], issuer_keys=issuer)
            if got is not None:
                index.append({"document_id": TORVALE_ORDER, "model_ct": header_ct(TORVALE), "model": "Torvale Order Header", "record_dir": "halvorsen/torvale_order_header", "from_state": "OrderInTransit",
                              "order_id": TORVALE_ORDER, "invoice_id": None, "record_file": spath.name, "record_sha256": sha, "condition_file": f"conditions/{TORVALE_ORDER}-delivered.json",
                              "previous_receipt_id": released["receipt_id"], "settled_name": f"{TORVALE_ORDER.lower()}-delivered-settled", **got})
                index_path.write_text(json.dumps(index, indent=2) + "\n")
    elif released:
        print(f"  no {spath.name} under {IMPORT_ROOT}: run `make generate` after the release Receipt, then settle again for delivery")
    print(f"{len(index)} Receipts in settlement/receipts; index.json written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
