"""Immutable material and destination window for a film job."""


class LabError(ValueError):
    """Material, evidence or operation that the darkroom cannot accept."""


def object_keys(data, keys):
    if not isinstance(data, dict) or set(data) != set(keys):
        raise LabError(f"expected fields: {', '.join(sorted(keys))}")
    return data


def integer(value, least=0, most=10**9):
    if type(value) is not int or not least <= value <= most:
        raise LabError(f"count must be between {least} and {most}")
    return value


def key(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise LabError("invalid strip or source identifier")
    if not all(ch.isascii() and (ch.isalnum() or ch in '-_.') for ch in value):
        raise LabError("invalid strip or source identifier")
    return value


def material(data):
    object_keys(data, {'lot', 'due', 'pixels'})
    pixels = data['pixels']
    if not isinstance(pixels, list) or len(pixels) != 4:
        raise LabError("the light box needs exactly four source pixels")
    return {'lot': key(data['lot']), 'due': integer(data['due'], 1),
            'pixels': [integer(pixel, 0, 255) for pixel in pixels]}


def mode(value):
    if value not in ('preview', 'full'):
        raise LabError("unknown exposure format")
    return value


def pixels_for(values, format_name):
    if mode(format_name) == 'full':
        return list(values)
    return [(values[i] + values[i + 1]) // 2 for i in (0, 2)]


def pgm(values):
    return f"P2\n{len(values)} 1\n255\n{' '.join(str(value) for value in values)}\n"


def profiles(data):
    checked = material(data)
    pixels = checked['pixels']
    return [{'format': format_name, 'width': len(row), 'tone_floor': min(row), 'tone_peak': max(row)}
            for format_name in ('preview', 'full') for row in (pixels_for(pixels, format_name),)]


def picture_scope(document):
    data = material(document)
    return {'lot': data['lot'], 'due': data['due'], 'formats': profiles(data)}
