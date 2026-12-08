"""
The same order under two retailers' models: what each requires, where they differ, and what each refuses.

    from ubl.profiles import two_models
    exhibit = two_models(kestrel_records, torvale_records)

Each order is written as the UBL 2.3 Order its own profile writes, then read into both profiles' records and
validated: the header under each profile's header model (Order Header, Torvale Order Header), where the profiles
differ, and the lines under Order Line, which both compose. What a model refuses is named value by value: a value outside a list, a
requirement the record does not meet, a kind of document the list does not know. The result is data for a page,
not a verdict: both models compose the same components, and each says what it needs.
"""
from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from typing import Any

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "datagen"))
from order import KESTREL, TORVALE, Profile, read_order, write_order  # noqa: E402
from records import KINDS, Records, records  # noqa: E402
from schema import DMLIB, Schema  # noqa: E402
from shared import TRANSLATOR, TRANSLATOR_ID, model_ct  # noqa: E402

TITLES = {KESTREL.ct: "Order", TORVALE.ct: "Torvale Order"}
RETAILERS = {KESTREL.ct: "Kestrel Mercantile", TORVALE.ct: "Torvale Markets"}


def header_ct(profile: Profile) -> str:
    """The model of the profile's header record, where its requirements are."""
    return model_ct(KINDS[profile.document].header)


@lru_cache(maxsize=None)
def schema_for(ct: str):
    from sdcvalidator import build_xsd11_schema
    return build_xsd11_schema(os.path.join(DMLIB, f"dm-{ct}.xsd"), uri_mapper={"https://semanticdatacharter.com/ns/sdc4/sdc4.xsd": os.path.abspath(os.path.join(DMLIB, "sdc4.xsd"))}, validation="lax")


def requirements_of(profile: Profile) -> list[dict]:
    """What the profile's schema requires, read from its assertions: the cluster, and the members it must hold."""
    xsd = open(os.path.join(DMLIB, f"dm-{header_ct(profile)}.xsd"), encoding="utf-8").read()
    s = Schema.for_dm(header_ct(profile))
    out = []
    for m in re.finditer(r'<xsd:complexType name="mc-([a-z0-9]{24})"(.*?)</xsd:complexType>', xsd, re.S):
        cluster, body = m.group(1), m.group(2)
        required = re.findall(r'<xsd:assert test="exists\(ms-([a-z0-9]{24})\)', body)
        if required:
            out.append({"cluster": s.label.get(cluster, cluster), "requires": [s.label.get(ct, ct) for ct in required]})
    return out


def _named(error: str) -> str:
    """A validation error as a reader would say it: the value refused and the list it failed, or the cluster whose requirement failed."""
    m = re.search(r"failed validating '([^']*)' with XsdEnumerationFacets\((\[[^\]]*\])\)", error)
    if m:
        return f"{m.group(1)!r} is not in the list {m.group(2)}"
    m = re.search(r"failed validating (\S+) with XsdMaxInclusiveFacet\(value=(\S+),", error)
    if m:
        return f"{m.group(1)} exceeds the maximum {m.group(2)}"
    m = re.search(r"failed validating (\S+) with XsdMinInclusiveFacet\(value=(\S+),", error)
    if m:
        return f"{m.group(1)} is below the minimum {m.group(2)}"
    m = re.search(r"XsdPatternFacets\(\[(.*?)\]\)", error)
    if m:
        return f"the value does not match the pattern {m.group(1)}"
    m = re.search(r"ms-([a-z0-9]{24})' at 0x[0-9a-f]+> with XsdAssert", error)
    if m:
        return f"a requirement of the cluster {m.group(1)} is not met"
    return error.split("\n")[0][:160]


def refusals(instance_xml, ct: str) -> list[str]:
    """What a model refuses in a record, named value by value. Given a document's records and a profile's model, the
    header is checked under the profile's header model and each line under its line model."""
    if isinstance(instance_xml, Records):
        from order import PROFILES  # noqa: E402
        profile = PROFILES[ct]
        out = set(refusals(instance_xml.header, header_ct(profile)))
        line_ct = model_ct(KINDS[profile.document].lines[2])
        for xml in instance_xml.lines:
            out.update(refusals(xml, line_ct))
        return sorted(out)
    s = Schema.for_dm(ct)
    out = []
    for e in schema_for(ct).iter_errors(instance_xml):
        text = str(e)
        m = re.search(r"ms-([a-z0-9]{24})' at 0x[0-9a-f]+> with XsdAssert", text)
        if m:
            out.append(f"a requirement of {s.label.get(m.group(1), m.group(1))!r} is not met")
        else:
            out.append(_named(text))
    return sorted(set(out))


def under(ubl_xml: str, profile: Profile, document_id: str, buyer: str, when: str) -> dict[str, Any]:
    """A UBL Order read into a profile's records and validated: the header under the profile's header model, each line under Order Line."""
    values = read_order(ubl_xml, profile)
    recs = records(profile.document, values, document_id=document_id, buyer=buyer, when=when,
                   source=(f"urn:order:{document_id}:ubl", f"{document_id}.xml", "The UBL 2.3 Order received"), agent=(TRANSLATOR_ID, TRANSLATOR, "Read"))
    line_ct = model_ct(KINDS[profile.document].lines[2])
    refused = set(refusals(recs.header, header_ct(profile)))
    for xml in recs.lines:
        refused.update(refusals(xml, line_ct))
    return {"model": KINDS[profile.document].header, "retailer": RETAILERS[profile.ct], "ct_id": header_ct(profile), "values": len(values), "refused": sorted(refused)}


def two_models(kestrel: Records, torvale: Records) -> dict[str, Any]:
    """Both orders, each as its own UBL document, each read into both profiles' records: what each requires and what it refuses."""
    orders = []
    for recs, profile in ((kestrel, KESTREL), (torvale, TORVALE)):
        ubl = write_order(recs, profile)
        order_id = re.search(r"<label>Order ID</label>\s*<xdstring-value>([^<]*)<", recs.header).group(1)
        buyer = RETAILERS[profile.ct] + ", Inc."
        orders.append({"order_id": order_id, "written_by": RETAILERS[profile.ct], "own_model": TITLES[profile.ct],
                       "under": [under(ubl, p, order_id, buyer, "2026-06-01T12:00:00") for p in (KESTREL, TORVALE)]})
    return {"models": [{"model": KINDS[p.document].header, "retailer": RETAILERS[p.ct], "ct_id": header_ct(p), "requirements": requirements_of(p)} for p in (KESTREL, TORVALE)], "orders": orders}
