"""Size and encoding boundaries for all desk JSON documents."""
import json

from .strip import LabError


MAX_DOC = 262144
MAX_INTEGER_DIGITS = 20


def unique_fields(pairs):
    doc = {}
    for key, value in pairs:
        if key in doc:
            raise LabError(f"duplicate document field: {key}")
        doc[key] = value
    return doc


def read_document(data):
    if len(data) > MAX_DOC:
        raise LabError("document is too large")
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=unique_fields, parse_constant=reject_constant,
                          parse_int=read_integer)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise LabError("expected a UTF-8 JSON document") from exc


def read_file(path):
    with path.open('rb') as source:
        return read_document(source.read(MAX_DOC + 1))


def reject_constant(name):
    raise LabError(f'invalid JSON numeric constant: {name}')


def read_integer(raw):
    digits = raw[1:] if raw.startswith('-') else raw
    if len(digits) > MAX_INTEGER_DIGITS:
        raise LabError('document integer exceeds the supported precision')
    return int(raw)
