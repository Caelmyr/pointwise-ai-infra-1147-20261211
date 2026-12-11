"""Portable photocell strip files produced and read on the shop bench."""
from hashlib import sha256
from json import dumps

from .strip import LabError, integer, key, mode, object_keys, pixels_for


MAX_PGM = 128


def read_pgm(text):
    if not isinstance(text, str) or len(text) > MAX_PGM or not text.isascii():
        raise LabError("invalid strip image data")
    fields = text.split()
    if len(fields) < 4 or fields[0] != 'P2' or fields[2:4] != ['1', '255']:
        raise LabError("only one-row P2 strip images are readable")
    numeric = decimal_samples(fields[1:])
    width = integer(numeric[0], 2, 4)
    if width not in (2, 4) or width != len(fields) - 4:
        raise LabError("incorrect strip image width")
    pixels = [integer(sample, 0, 255) for sample in numeric[3:]]
    return {'width': width, 'pixels': pixels, 'peak': max(pixels), 'darkest': min(pixels)}



def decimal_samples(fields):
    samples = []
    for entry in fields:
        if not entry.isdecimal() or len(entry) > 3:
            raise LabError('strip image contains an invalid decimal sample')
        samples.append(int(entry))
    return samples


def inspect(doc):
    object_keys(doc, {'film', 'format', 'at', 'width', 'pgm'})
    format_name = mode(doc['format'])
    result = read_pgm(doc['pgm'])
    expected = 2 if format_name == 'preview' else 4
    if integer(doc['width'], 2, 4) != result['width'] or result['width'] != expected:
        raise LabError("image width disagrees with its label")
    return {'film': key(doc['film']), 'format': format_name, 'at': integer(doc['at']), **result}


def image_id(doc):
    inspected = inspect(doc)
    body = dumps(inspected, sort_keys=True, separators=(',', ':'))
    return sha256(body.encode('ascii')).hexdigest()


def stripe_profile(pixels):
    total = sum(pixels)
    jumps = [b - a for a, b in zip(pixels, pixels[1:])]
    top = max(pixels)
    return {'width': len(pixels), 'mean_level': {'numerator': total, 'denominator': len(pixels)},
            'peak_indices': [i for i, value in enumerate(pixels) if value == top],
            'signed_neighbor_deltas': jumps, 'max_contrast': top - min(pixels)}


def compare_images(left, right):
    previous, incoming = inspect(left), inspect(right)
    if previous['film'] != incoming['film']:
        raise LabError('strip images refer to different material')
    same_format = previous['format'] == incoming['format']
    previous_samples = previous['pixels']
    incoming_samples = incoming['pixels']
    if previous['width'] != incoming['width']:
        if previous['width'] > incoming['width']:
            previous_samples = pixels_for(previous_samples, 'preview')
        else:
            incoming_samples = pixels_for(incoming_samples, 'preview')
    observations = []
    for position, (old, new) in enumerate(zip(previous_samples, incoming_samples)):
        observations.append({'station': position, 'previous': old, 'incoming': new, 'delta': new - old})
    return {'film': previous['film'], 'same_format': same_format, 'width_compared': len(observations),
            'same_samples': previous_samples == incoming_samples, 'observations': observations,
            'previous_stamp': previous['at'], 'incoming_stamp': incoming['at']}


def receiver(document):
    image = inspect(document)
    return {**image, 'digest': image_id(document), 'tones': stripe_profile(image['pixels'])}


def compare_set(documents):
    if not isinstance(documents, list) or not 2 <= len(documents) <= 16:
        raise LabError('supply at least two and at most sixteen strip images')
    initial = documents[0]
    comparisons = [compare_images(initial, doc) for doc in documents[1:]]
    return {'reference': image_id(initial), 'format': inspect(initial)['format'],
            'comparisons': comparisons}
