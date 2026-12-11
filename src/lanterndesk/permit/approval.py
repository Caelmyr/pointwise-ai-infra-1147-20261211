"""Plans bind first-open evidence to the intended delivery format."""
from ..film import LabError, integer, key, mode, object_keys
from ..forecast import DURATION, checked_forecast, forecast


def plan(state, preferred=None):
    material = state['material']
    format_name = mode(preferred) if preferred is not None else 'full'
    duration = DURATION[format_name]
    proof = forecast(state['reports'], material['due'] - duration)
    if not proof['eligible']:
        raise LabError("insufficient assured on-time evidence for this format")
    return {'film': state['film'], 'lot': material['lot'], 'format': format_name,
            'due': material['due'], 'duration': duration, 'proof': proof}


def approve(state, doc):
    checked = activation_document(doc)
    if checked['film'] != state['film']:
        raise LabError('plan belongs to another strip')
    if checked['lot'] != state['material']['lot'] or checked['due'] != state['material']['due']:
        raise LabError('plan does not match current material and due stamp')
    if plan(state, checked['format']) != checked:
        raise LabError('plan does not match current film and evidence')
    return checked


def activation_document(doc):
    object_keys(doc, {'film', 'lot', 'format', 'due', 'duration', 'proof'})
    film = key(doc['film'])
    lot = key(doc['lot'])
    due = integer(doc['due'], 1)
    duration = integer(doc['duration'], 1)
    format_name = mode(doc['format'])
    evidence = checked_forecast(doc['proof'])
    if duration != DURATION[format_name]:
        raise LabError('planned exposure differs from its format')
    if evidence['cutoff'] != due - duration:
        raise LabError('startup cutoff differs from the receiving window')
    if not evidence['eligible']:
        raise LabError('a plan must carry assured evidence')
    return {'film': film, 'lot': lot, 'due': due, 'duration': duration,
            'format': format_name, 'proof': evidence}


def permit_for_resume(state):
    if state['box']['phase'] != 'dark':
        raise LabError("exposure is not paused")
    job = state['plan']
    box = state['box']
    remaining = job['duration'] - box['spent']
    if remaining <= 0:
        raise LabError("stored exposure has no resumable position")
    # Only the unexposed dose still has to run; the pause itself walked the
    # shared grid clock, so the projected finish is now + remaining ticks.
    if box['now'] + remaining > job['due']:
        raise LabError("remaining exposure cannot finish inside the receiving window")
