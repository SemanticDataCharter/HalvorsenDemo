"""
A business document as the records the Business Documents library makes of it (4.2.0): one header record and one
record per line, and per handling unit for the despatch and receipt documents, chained by the document's identifier.

The generators, the UBL readers and the round-trip comparisons work on one flat view of a document: label paths under
"<Document> Governed Record/<Document>/", the lines and handling units as numbered slots, an address as a US Address or
an International Address. That view is the document; the records are how it is held. This module turns one into the
other and back:

    split("Order", values)                -> Parts(header values, [line values], [unit values]), keyed for the records
    records("Order", values, **record)    -> Records(header xml, [line xml], [unit xml])
    tree("Order", records)                -> the flat view as a Node tree, for the UBL writers
    flat("Order", records)                -> the flat view as label paths, for comparisons

The records differ from the document view in three ways, each undone exactly by the way back:

* the root: "<Header> Governed Record/<Header>/" for the header; "<Line> Governed Record/<Line>/<Line>/" for a line,
  beside "Document ID"; a handling unit likewise, with "Sequence In Parent";
* three clusters renamed, each in one document: the Order's Payment Means is Payment Means Instruction, the Despatch
  Advice's Shipment is Shipment Summary, the Receipt Advice's Receipt Shipment is Receipt Shipment Summary;
* every address is one Postal Address (ISO 19160-4). A US Address is the one whose country is US: its ZIP Code is the
  Postal Code and its State Code the Region Name.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from typing import Any

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "datagen"))
from engine import Quantity  # noqa: E402
from instance import Node, read_tree  # noqa: E402
from schema import Schema  # noqa: E402


@dataclass(frozen=True)
class Kind:
    document: str                                   # the document as the flat view names it
    header: str                                     # the header record's title
    lines: tuple[str, str, str]                     # (lines cluster, numbered line label, line record title)
    units: tuple[str, str, str, str] | None = None  # (cluster holding them, units cluster, numbered unit label, unit record title)
    renamed: tuple[tuple[str, str], ...] = ()       # (the document's cluster, the header record's name for it)


KINDS = {k.document: k for k in (
    Kind("Order", "Order Header", ("Order Lines", "Order Line", "Order Line"), renamed=(("Payment Means/", "Payment Means Instruction/"),)),
    Kind("Torvale Order", "Torvale Order Header", ("Order Lines", "Order Line", "Order Line")),
    Kind("Order Response", "Order Response Header", ("Order Response Lines", "Order Response Line", "Order Response Line")),
    Kind("Despatch Advice", "Despatch Advice Header", ("Despatch Lines", "Despatch Line", "Despatch Line"),
         ("Shipment", "Transport Handling Units", "Transport Handling Unit", "Transport Handling Unit"), renamed=(("Shipment/", "Shipment Summary/"),)),
    Kind("Receipt Advice", "Receipt Advice Header", ("Receipt Lines", "Receipt Line", "Receipt Line"),
         ("Receipt Shipment", "Received Handling Units", "Received Handling Unit", "Received Handling Unit"), renamed=(("Receipt Shipment/", "Receipt Shipment Summary/"),)),
    Kind("Invoice", "Invoice Header", ("Invoice Lines", "Invoice Line", "Invoice Line")),
    Kind("Credit Note", "Credit Note Header", ("Credit Note Lines", "Credit Note Line", "Credit Note Line")),
    Kind("Remittance Advice", "Remittance Advice Header", ("Remittance Advice Lines", "Remittance Advice Line", "Remittance Advice Line")),
)}

POSTAL = "Postal Address (ISO 19160-4)"
#: A US Address's and an International Address's leaves, and where each sits in the postal address.
TO_POSTAL = {"Address (Line 1)": "Thoroughfare", "Address (Line 2)": "Supplementary Delivery Point Data", "City Name": "Locality/City Name",
             "US ZIP Code": "Postal Code", "Postal Code": "Postal Code", "US State Code": "Locality/Region Name", "Region Name": "Locality/Region Name",
             "Address Use": "Address Use", "Country Code ISO 3166": "Country/Country Code ISO 3166"}
FROM_POSTAL_US = {"Thoroughfare": "Address (Line 1)", "Supplementary Delivery Point Data": "Address (Line 2)", "Locality/City Name": "City Name",
                  "Postal Code": "US ZIP Code", "Locality/Region Name": "US State Code", "Address Use": "Address Use",
                  "Country/Country Code ISO 3166": "Country Code ISO 3166"}
FROM_POSTAL_INTL = dict(FROM_POSTAL_US, **{"Postal Code": "Postal Code", "Locality/Region Name": "Region Name"})
_ADDRESS = re.compile(r"(?:^|/)(US Address|International Address)/(.+)$")


def _root(title: str) -> str:
    return f"{title} Governed Record/{title}/"


def _rename(kind: Kind, path: str, back: bool = False) -> str:
    """A header cluster the record names differently from the document (the Order's Payment Means is the header's
    Payment Means Instruction; the Torvale Order names it so already)."""
    for old, new in kind.renamed:
        a, b = (new, old) if back else (old, new)
        if path.startswith(a):
            return b + path[len(a):]
    return path


def _to_postal(path: str) -> str:
    m = _ADDRESS.search(path)
    if not m:
        return path
    start = m.start(1)
    return path[:start] + f"{POSTAL}/" + TO_POSTAL[m.group(2)]


def _from_postal(values: dict[str, Any]) -> dict[str, Any]:
    """Every postal address back to the US Address or International Address the document view names, by its country."""
    out, groups = {}, {}
    for path, value in values.items():
        i = path.find(f"{POSTAL}/")
        if i < 0:
            out[path] = value
        else:
            groups.setdefault(path[:i], {})[path[i + len(POSTAL) + 1:]] = value
    for prefix, leaves in groups.items():
        us = leaves.get("Country/Country Code ISO 3166") == "US"
        names = FROM_POSTAL_US if us else FROM_POSTAL_INTL
        for leaf, value in leaves.items():
            if leaf not in names:
                raise ValueError(f"{prefix}{POSTAL}/{leaf} has no place in the document's {'US' if us else 'International'} Address")
            out[f"{prefix}{'US Address' if us else 'International Address'}/{names[leaf]}"] = value
    return out


@dataclass
class Parts:
    """A document's values keyed for its records: the header, then each line, then each handling unit, in order."""
    header: dict[str, Any]
    lines: list[dict[str, Any]] = field(default_factory=list)
    units: list[dict[str, Any]] = field(default_factory=list)


def split(document: str, values: dict[str, Any], document_id: str) -> Parts:
    """The flat view of a document as the values of its records."""
    k = KINDS[document]
    root = _root(document)
    lines_c, line_l, line_t = k.lines
    line_re = re.compile(rf"{re.escape(lines_c)}/{re.escape(line_l)} (\d+)/{re.escape(line_l)}/(.+)$")
    unit_re = None
    if k.units:
        holder, units_c, unit_l, unit_t = k.units
        unit_re = re.compile(rf"{re.escape(holder)}/{re.escape(units_c)}/{re.escape(unit_l)} (\d+)/{re.escape(unit_l)}/(.+)$")
    header, lines, units = {}, {}, {}
    for path, value in values.items():
        if value is None:
            continue
        if not path.startswith(root):
            raise ValueError(f"{path!r} is not under {root!r}")
        rest = path[len(root):]
        m = line_re.match(rest)
        if m:
            lines.setdefault(int(m.group(1)), {})[_root(line_t) + f"{line_t}/" + _to_postal(m.group(2))] = value
            continue
        m = unit_re.match(rest) if unit_re else None
        if m:
            units.setdefault(int(m.group(1)), {})[_root(unit_t) + f"{unit_t}/" + _to_postal(m.group(2))] = value
            continue
        header[_root(k.header) + _to_postal(_rename(k, rest))] = value
    parts = Parts(header)
    for n in sorted(lines):
        parts.lines.append({**lines[n], _root(line_t) + "Document ID": document_id})
    for n in sorted(units):
        parts.units.append({**units[n], _root(k.units[3]) + "Document ID": document_id,
                            _root(k.units[3]) + "Sequence In Parent": Quantity(str(n), _sequence_units(k.units[3]))})
    return parts


def _sequence_units(title: str) -> str:
    from shared import model_ct  # noqa: E402 - datagen's resolver, by title
    s = Schema.for_dm(model_ct(title))
    units = s.units_enums(f"{title} Governed Record/{title}/Sequence In Parent")
    return units[0] if units else ""


@dataclass
class Records:
    """A document's records: the header's XML, each line's and each handling unit's, in order."""
    document: str
    header: str
    lines: list[str] = field(default_factory=list)
    units: list[str] = field(default_factory=list)

    def all(self) -> list[str]:
        return [self.header, *self.lines, *self.units]

    def __contains__(self, text: str) -> bool:
        """Whether any of the document's records holds the text (as a check on one record's XML did)."""
        return any(text in xml for xml in self.all())


def records(document: str, values: dict[str, Any], *, document_id: str, rng=None, instance_ids=None, **record_args) -> Records:
    """The records of one document, written by datagen's ``record()`` (each its own instance, the same provenance).

    ``instance_ids`` (a ``random.Random``) gives every record its instance id in turn, so a regenerated record keeps
    its bytes; without it each id is drawn from ``rng``.
    """
    import random  # noqa: E402
    from shared import cuid_generator, record  # noqa: E402
    k = KINDS[document]
    parts = split(document, values, document_id)
    given = record_args.pop("instance_id", None)   # a generator's own id for the document: the header's, the others derived from it

    def one(title, vals, n=0):
        if instance_ids is not None:
            iid = cuid_generator(instance_ids)
        elif given is not None:
            iid = given if n == 0 else cuid_generator(random.Random(f"{given}:{title}:{n}"))
        else:
            iid = None
        return record(title, vals, document=document, document_id=document_id, rng=rng, instance_id=iid, **record_args)

    return Records(document, one(k.header, parts.header),
                   [one(k.lines[2], v, n) for n, v in enumerate(parts.lines, 1)],
                   [one(k.units[3], v, n) for n, v in enumerate(parts.units, 1)] if k.units else [])


def flat(document: str, recs: Records) -> dict[str, Any]:
    """The flat view of a document from its records: the inverse of ``split``."""
    from shared import model_ct  # noqa: E402
    k = KINDS[document]
    root = _root(document)

    def paths(title: str, xml: str) -> dict[str, Any]:
        tree = read_tree(xml, Schema.for_dm(model_ct(title)))
        node = tree.get(f"{title} Governed Record", title)
        return node.paths() if node is not None else {}

    out = {root + _rename(k, p, back=True): v for p, v in _from_postal(paths(k.header, recs.header)).items()}
    lines_c, line_l, line_t = k.lines
    for n, xml in enumerate(recs.lines, 1):
        for p, v in _from_postal(paths(line_t, xml)).items():
            if p.startswith(f"{line_t}/"):
                out[root + f"{lines_c}/{line_l} {n}/{line_l}/" + p[len(line_t) + 1:]] = v
    if k.units:
        holder, units_c, unit_l, unit_t = k.units
        for n, xml in enumerate(recs.units, 1):
            for p, v in _from_postal(paths(unit_t, xml)).items():
                if p.startswith(f"{unit_t}/"):
                    out[root + f"{holder}/{units_c}/{unit_l} {n}/{unit_l}/" + p[len(unit_t) + 1:]] = v
    return out


def tree(document: str, recs: Records) -> Node:
    """The flat view as the Node tree a UBL writer walks: the tree ``read_tree`` gave of the retired document model."""
    top = Node("")
    for path, value in flat(document, recs).items():
        node = top
        labels = path.split("/")
        for label in labels[:-1]:
            node = node.kids.setdefault(label, Node(label))
        node.kids[labels[-1]] = Node(labels[-1], value=value)
    return top


def view(document: str, doc: "Records | str", ct: str) -> Node:
    """What a UBL writer walks: the tree of a document's records, or of a whole-document record of the retired model."""
    if isinstance(doc, Records):
        if doc.document != document:
            raise ValueError(f"these are the records of a {doc.document}, not a {document}")
        return tree(document, doc)
    return read_tree(doc, Schema.for_dm(ct))


def app_label(title: str) -> str:
    """The app, and the import directory, a record type is loaded into: "Order Header" -> "order_header"."""
    return title.lower().replace(" ", "_")


def write_records(side_dir: str, recs: Records, name: str) -> list[str]:
    """A document's records into the side's import directories, one per record type: the header as <name>, each line
    and handling unit as <name>-<n> in document order."""
    from shared import write_record  # noqa: E402
    k = KINDS[recs.document]
    out = [write_record(os.path.join(side_dir, app_label(k.header)), app_label(k.header), recs.header, name=name)]
    for n, xml in enumerate(recs.lines, 1):
        out.append(write_record(os.path.join(side_dir, app_label(k.lines[2])), app_label(k.lines[2]), xml, name=f"{name}-{n}"))
    for n, xml in enumerate(recs.units, 1):
        out.append(write_record(os.path.join(side_dir, app_label(k.units[3])), app_label(k.units[3]), xml, name=f"{name}-{n}"))
    return out


def load_records(side_dir: str, document: str, name: str, *, header_file: str | None = None) -> Records:
    """A document's records as write_records left them in a side's import directories (``name`` as written there);
    ``header_file`` reads the header from another file of the same directory (a settled header, say)."""
    import glob  # noqa: E402
    k = KINDS[document]

    def read(path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def numbered(title):
        d = os.path.join(side_dir, app_label(title))
        files = glob.glob(os.path.join(d, f"{app_label(title)}-{name}-*.xml"))
        pick = [(int(m.group(1)), f) for f in files if (m := re.search(rf"-{re.escape(name)}-(\d+)\.xml$", f))]
        return [read(f) for _, f in sorted(pick)]

    hdir = os.path.join(side_dir, app_label(k.header))
    header = read(os.path.join(hdir, header_file or f"{app_label(k.header)}-{name}.xml"))
    return Records(document, header, numbered(k.lines[2]), numbered(k.units[3]) if k.units else [])
