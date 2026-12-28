"""
The record's JSON projection, read from its validated XML (governed-data-kits PRD, 3.1, P3).

A port of the governed data kit's projectRecord (SDCStudio's appgen/templates/supabase/runtime/record.ts),
driven by the same structure: utils/record_structure.json, which SDCStudio's kit generator wrote from the
model's published XSD. So a record projects here to the same JSON a kit's gate stores: nested as the model's
clusters are, each component keyed by a name from its label, a component that may repeat an array, each value
an object ({ctId, value, units, ev, ...}). The record is the XML; the JSON is derived from it, never the other way.
"""
import json
import math
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

SDC4 = 'https://semanticdatacharter.com/ns/sdc4/'
STRUCTURE = Path(__file__).resolve().parent / 'record_structure.json'

EXCEPTIONAL_VALUE_NAMES = {
    'INV': 'Invalid', 'OTH': 'Other', 'UNC': 'Unencoded', 'NI': 'No Information', 'NA': 'Not Applicable',
    'UNK': 'Unknown', 'ASKU': 'Asked but Unknown', 'ASKR': 'Asked and Refused', 'NASK': 'Not Asked',
    'NAV': 'Not Available', 'MSK': 'Masked', 'DER': 'Derived', 'PINF': 'Positive Infinity',
    'NINF': 'Negative Infinity', 'TRC': 'Trace', 'QS': 'Sufficient Quantity',
}
NUMERIC = {
    'decimal', 'integer', 'int', 'long', 'short', 'byte', 'float', 'double', 'nonNegativeInteger', 'positiveInteger',
    'negativeInteger', 'nonPositiveInteger', 'unsignedInt', 'unsignedLong', 'unsignedShort', 'unsignedByte',
}
NUMBER = re.compile(r'[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?')
#: The lexical form each temporal element (xdtemporal-<form>) names, as the kit runtime's TEMPORAL_FORMS.
TEMPORAL_FORMS = {
    'duration': re.compile(r'-?P'),
    'datetime': re.compile(r'-?\d{4,}-\d{2}-\d{2}T'),
    'date': re.compile(r'-?\d{4,}-\d{2}-\d{2}(Z|[+-]\d{2}:\d{2})?$'),
    'time': re.compile(r'\d{2}:\d{2}'),
    'year-month': re.compile(r'-?\d{4,}-\d{2}(Z|[+-]\d{2}:\d{2})?$'),
    'year': re.compile(r'-?\d{4,}(Z|[+-]\d{2}:\d{2})?$'),
    'month-day': re.compile(r'--\d{2}-\d{2}'),
    'month': re.compile(r'--\d{2}(Z|[+-]\d{2}:\d{2})?$'),
    'day': re.compile(r'---\d{2}'),
}
#: A text value an Exceptional Value replaced: the key is left out, as JSON leaves out undefined.
UNDEFINED = object()


class RecordShapeError(Exception):
    """The record does not fit the model's structure."""


@lru_cache(maxsize=1)
def record_structure() -> Dict[str, Any]:
    if not STRUCTURE.exists():
        raise RecordShapeError(f'{STRUCTURE.name} is missing: the app was generated without its published XSD')
    return json.loads(STRUCTURE.read_text(encoding='utf-8'))


def project_record(xml_content: str, structure: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A record's JSON projection, from its XML (the validated record, never the input)."""
    data = structure or record_structure()
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        raise RecordShapeError(f'the record is not well-formed XML: {e}') from e
    return Projector(data['structure'], data['components']).record(root)


def search_text(projection: Any) -> str:
    """The projection's values, as one string for the app's full-text search."""
    parts: List[str] = []

    def walk(v: Any, key: str = '') -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        elif v is not None and key not in ('ctId', 'adapter'):
            parts.append(str(v).lower() if isinstance(v, bool) else str(v))

    walk(projection)
    return ' '.join(parts)


def local_of(name: str) -> str:
    return name[name.find('}') + 1:]


def ns_of(el: ET.Element) -> str:
    return el.tag[1:el.tag.find('}')] if el.tag.startswith('{') else ''


def text_of(el: ET.Element) -> str:
    return ''.join(el.itertext())


def parse_text(text: str, builtin: str):
    if builtin in NUMERIC:
        t = text.strip()
        if not NUMBER.fullmatch(t):
            return False, text
        n = float(t)
        if not math.isfinite(n):
            return False, text
        # As JavaScript's Number writes it: an integral value without a fraction.
        if n.is_integer() and abs(n) < 2 ** 53:
            return True, int(n)
        return True, n
    if builtin == 'boolean':
        t = text.strip()
        if t in ('true', '1'):
            return True, True
        if t in ('false', '0'):
            return True, False
        return False, text
    return True, text


def boolean_word(shape: Dict[str, Any], value: bool) -> str:
    """The word a boolean is written as: true or false, or the first the model allows when it does not allow that."""
    plain = 'true' if value else 'false'
    allowed = shape.get('values', [[], []])[0 if value else 1]
    return plain if plain in allowed or not allowed else allowed[0]


class Projector:
    def __init__(self, model: Dict[str, Any], components: Dict[str, Any]):
        self.model = model
        self.components = components
        self.adapters = model['adapters']
        self.substitutes = model.get('substitutes', {})

    def component(self, ct_id: str) -> Dict[str, Any]:
        c = self.components.get(f'mc-{ct_id}')
        if c is None:
            raise RecordShapeError(f'component {ct_id} is not in this structure')
        # The model's words for true and for false, when it names them.
        values = self.model.get('booleans', {}).get(ct_id)
        if values:
            return {**c, 'members': [{**m, 'shape': {**m['shape'], 'values': values}} if m['shape']['kind'] == 'boolean' else m
                                     for m in c['members']]}
        return c

    def matches(self, m: Dict[str, Any], el: ET.Element) -> bool:
        s = m['shape']
        kind = s['kind']
        if kind == 'item':
            name = local_of(el.tag)
            ct = name[3:] if ns_of(el) == SDC4 and name.startswith('ms-') else ''
            return ct in self.adapters or f'mc-{ct}' in self.components
        if kind in ('boolean', 'temporal'):
            return el.tag in s['elements']
        if kind == 'ev':
            return ns_of(el) == SDC4 and local_of(el.tag) in EXCEPTIONAL_VALUE_NAMES
        if kind == 'substitution':
            return el.tag == s['head'] or any(el.tag == f'{{{SDC4}}}ms-{ct}' for ct in self.substitutes.get(s['head'], []))
        if kind == 'component':
            return el.tag == (f'{{{SDC4}}}ms-{s["adapter"]}' if s.get('adapter') else m['element'])
        return el.tag == m['element']

    def members(self, members: List[Dict[str, Any]], els: List[ET.Element], where: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        i = 0
        for m in members:
            found = []
            while i < len(els) and (m['max'] is None or len(found) < m['max']) and self.matches(m, els[i]):
                found.append(els[i])
                i += 1
            if 'fixed' in m or not found:
                continue  # a fixed element is the model's, not the record's
            values = [self.one(m, el, out, where) for el in found]
            if m['max'] == 1:
                if values[0] is not UNDEFINED:
                    out[m['key']] = values[0]
            else:
                out[m['key']] = [None if v is UNDEFINED else v for v in values]
        if i < len(els):
            raise RecordShapeError(f"{where}: element {els[i].tag} does not fit the model's structure")
        return out

    def one(self, m: Dict[str, Any], el: ET.Element, holder: Dict[str, Any], where: str) -> Any:
        s = m['shape']
        kind = s['kind']
        if kind == 'text':
            ok, value = parse_text(text_of(el), s['builtin'])
            if not ok:
                # The lexical form an Exceptional Value replaced, kept as the record carries it.
                if m['key'] != 'value':
                    raise RecordShapeError(f"{where}: {m['key']} '{text_of(el)}' is not a {s['builtin']}")
                holder['rawValue'] = value
                return UNDEFINED
            return value
        if kind == 'boolean':
            value = el.tag == s['elements'][0]
            # Another word the model allows, or, in a recovered record, text it does not (<true-value>maybe</true-value>).
            if text_of(el) != boolean_word(s, value):
                holder['rawValue'] = text_of(el)
            return value
        if kind == 'temporal':
            text = text_of(el)
            form = TEMPORAL_FORMS.get(local_of(el.tag)[len('xdtemporal-'):])
            # A lexical form its element does not allow is one an Exceptional Value replaced: kept as rawValue.
            if m['key'] == 'value' and form is not None and not form.match(text):
                holder['rawValue'] = text
                return UNDEFINED
            return text
        if kind == 'units':
            units = self.members(self.component(s['component'])['members'], list(el), f'{where}/units')
            # QA finding F10: an Exceptional Value on the units stands beside them, as a value's does.
            if 'ev' in units:
                holder[f"{m['key']}Ev"] = units['ev']
            return units.get('value', UNDEFINED)
        if kind == 'ev':
            return local_of(el.tag)
        if kind == 'component':
            target = (el[0] if len(el) else None) if s.get('adapter') else el
            if target is None or target.tag != m['element']:
                raise RecordShapeError(f"{where}: adapter ms-{s.get('adapter')} does not hold {m['element']}")
            return self.project_component(s['component'], target)
        if kind == 'object':
            return self.members(s['members'], list(el), f"{where}/{m['key']}")
        if kind == 'item':
            ct = local_of(el.tag)[3:]
            leaf = self.adapters.get(ct)
            if leaf is None:
                return self.project_component(ct, el)
            # A bare adapter: its one value, with the adapter's ct_id kept beside it.
            target = el[0] if len(el) else None
            if target is None or target.tag != f'{{{SDC4}}}ms-{leaf}':
                raise RecordShapeError(f'{where}: adapter ms-{ct} does not hold ms-{leaf}')
            value = self.project_component(leaf, target)
            return {'ctId': value.pop('ctId'), 'adapter': ct, **value}
        if kind == 'substitution':
            if el.tag == s['head']:
                return self.members(s.get('members', []), list(el), f"{where}/{m['key']}")
            return self.project_component(local_of(el.tag)[3:], el)
        raise RecordShapeError(f"{where}: {m['key']} holds open content (an abstract element), which is not projected")

    def project_component(self, ct_id: str, el: ET.Element) -> Dict[str, Any]:
        value = self.members(self.component(ct_id)['members'], list(el), f'mc-{ct_id}')
        return {'ctId': ct_id, **value}

    def record(self, root: ET.Element) -> Dict[str, Any]:
        if root.tag != self.model['root']:
            raise RecordShapeError(f"the record's root is {root.tag}, not {self.model['root']}")
        return {'ctId': self.model['ctId'], **self.members(self.model['members'], list(root), f"dm-{self.model['ctId']}")}
