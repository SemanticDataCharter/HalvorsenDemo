"""Validate a document's records, each under its own published model (the header, every line and handling unit)."""
import os
import re
from functools import lru_cache

from schema import DMLIB


@lru_cache(maxsize=None)
def _schema(ct: str):
    from sdcvalidator import build_xsd11_schema
    return build_xsd11_schema(os.path.join(DMLIB, f"dm-{ct}.xsd"),
                              uri_mapper={"https://semanticdatacharter.com/ns/sdc4/sdc4.xsd": os.path.abspath(os.path.join(DMLIB, "sdc4.xsd"))}, validation="lax")


class RecordsSchema:
    """``iter_errors`` over every record of a document, as a single model's schema iterates one record."""

    def iter_errors(self, recs):
        for xml in recs.all():
            ct = re.search(r"dm-([a-z0-9]{24})", xml[:3000]).group(1)
            yield from _schema(ct).iter_errors(xml)
