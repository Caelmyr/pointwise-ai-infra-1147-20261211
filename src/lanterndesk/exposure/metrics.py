"""Explain elapsed operation using wall time and actual lit time separately."""
from ..film import LabError, inspect, integer, stripe_profile


def timing(state):
    stage = state['box']
    plan = state['plan']
    started = stage['wake']
    due = state['material']['due']
    wall = stage['now'] - started if started is not None else None
    return {'film': state['film'], 'phase': stage['phase'], 'at': stage['now'],
            'woke_at': started, 'wall_since_wake': wall, 'lit_ticks': stage['spent'],
            'dark_ticks': wall - stage['spent'] if wall is not None else None,
            'planned_ticks': plan['duration'] if plan else None, 'due': due}


def work_left(state):
    times = timing(state)
    budget = times['planned_ticks']
    remaining = budget - times['lit_ticks'] if budget is not None else None
    return {'film': times['film'], 'phase': times['phase'], 'remaining': remaining,
            'deadline_left': times['due'] - times['at'], 'as_of': times['at']}


def compare_receipt(state, document):
    reading = inspect(document)
    if reading['film'] != state['film']:
        raise LabError('receipt belongs to another strip')
    stored = state['receipt']
    if stored is None:
        raise LabError('no pickup is recorded in this vault')
    expected = inspect(stored)
    return {'film': reading['film'], 'same_samples': reading['pixels'] == expected['pixels'],
            'same_format': reading['format'] == expected['format'],
            'same_stamp': reading['at'] == expected['at'], 'matches': reading == expected,
            'picked_up_at': expected['at']}


def collected_image(state):
    if state['receipt'] is None:
        raise LabError('nothing collected yet')
    seen = inspect(state['receipt'])
    return {**seen, 'tones': stripe_profile(seen['pixels']),
            'within_window': seen['at'] <= state['material']['due']}


def contrast_at_pickup(state, minimum):
    minimum = integer(minimum, 0, 255)
    image = collected_image(state)
    contrast = image['tones']['max_contrast']
    return {'meets_level': contrast >= minimum, 'minimum': minimum,
            'observed': contrast, 'width': image['width'], 'film': image['film']}


def exposure_fraction(state):
    stage = timing(state)
    budget = stage['planned_ticks']
    if budget is None:
        return {'film': stage['film'], 'fraction': None, 'complete': False}
    actual = stage['lit_ticks']
    return {'film': stage['film'], 'fraction': {'numerator': actual, 'denominator': budget},
            'complete': actual == budget, 'elapsed_since_wake': stage['wall_since_wake']}


def pickup_schedule(state):
    left = work_left(state)
    missing = left['remaining']
    return {'film': left['film'], 'remaining': missing, 'phase': left['phase'],
            'finish_if_continuous': left['as_of'] + missing if missing is not None else None,
            'remaining_fits': missing <= left['deadline_left'] if missing is not None else None}
