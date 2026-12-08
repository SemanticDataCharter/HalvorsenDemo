"""
The index of Receipts held (settlement/index.json), one entry a Receipt, normalized.

The Receipts settle receipt advices between Kestrel Mercantile and Halvorsen Foods, and their entries name the header
record by receipt_advice_id under retailer/receipt_advice_header. Another entry may name a record of another model held
in another stack's import directory (a Torvale Order Header in the supplier's); every field a reader needs has a
default, so the entries for receipt advices stay short.
"""
from __future__ import annotations

#: 4.2.0: a Settlement Receipt names a document's header record (PRD D2): the record that carries the verdict and the
#: state. Its lines and handling units are chained to it by the document's identifier, not bound by the Receipt.
#: header title -> (the document, the label of the document's identifier, the retailer whose record it is, the settlement agent's system and name)
RECEIPT_ADVICE_CT = "gz2fyz3zinewabwfuh1r04rc"   # Receipt Advice Header 4.2.0
TORVALE_ORDER_CT = "v2sxi102cbslfzof0xr1b86d"    # Torvale Order Header 4.2.0
CTS = {"Receipt Advice Header": RECEIPT_ADVICE_CT, "Torvale Order Header": TORVALE_ORDER_CT}
MODELS = {
    "Receipt Advice Header": ("Receipt Advice", "Receipt Advice ID", "Kestrel Mercantile, Inc.", ("kestrel", "Kestrel Mercantile settlement agent")),
    "Torvale Order Header": ("Torvale Order", "Order ID", "Torvale Markets, Inc.", ("halvorsen", "Halvorsen Foods settlement agent")),
}


def norm(entry: dict) -> dict:
    """The entry with every field filled: the model, the record directory, the identifier and the state it left."""
    e = dict(entry)
    e.setdefault("model", "Receipt Advice Header")
    document, id_label, buyer, agent = MODELS[e["model"]]
    e.setdefault("model_ct", CTS[e["model"]])
    e.setdefault("document", document)
    e.setdefault("id_label", id_label)
    e.setdefault("buyer", buyer)
    e.setdefault("document_id", e.get("receipt_advice_id"))
    e.setdefault("record_dir", "retailer/receipt_advice_header")
    e.setdefault("from_state", "OrderProblem")
    e["agent"] = agent
    return e


def held_receipts(settlement_dir) -> list:
    """Every Receipt held in settlement/receipts/: the earlier links a chained Receipt is verified against, never fetched."""
    import json
    from pathlib import Path
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(settlement_dir, "receipts").glob("*.json"))]
