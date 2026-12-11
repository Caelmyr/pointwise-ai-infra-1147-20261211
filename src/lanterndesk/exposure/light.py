"""Durable physical time and elapsed-exposure positions."""
from ..film import LabError, integer


def undisturbed():
    return {'phase': 'cold', 'now': 0, 'spent': 0, 'wake': None}


def awaken(state, time):
    if state['plan'] is None or state['box']['phase'] != 'cold':
        raise LabError("one activated plan must precede the first wake")
    stamp = integer(time)
    return {'phase': 'lit', 'now': stamp, 'spent': 0, 'wake': stamp}


def expose(state, count):
    previous = state['box']
    if previous['phase'] != 'lit':
        raise LabError("lamp must be on to expose")
    steps = integer(count, 1)
    spent = previous['spent'] + steps
    remaining = state['plan']['duration'] - spent
    if remaining < 0:
        raise LabError("exposure exceeds plan")
    return {**previous, 'now': previous['now'] + steps, 'spent': spent,
            'phase': 'ready' if not remaining else 'lit'}


def idle(state, count):
    previous = state['box']
    if previous['phase'] != 'lit' or previous['spent'] == 0:
        raise LabError("only an underway exposure can pause")
    return {**previous, 'now': previous['now'] + integer(count, 1), 'phase': 'dark'}


def light_again(state):
    box = state['box']
    if box['phase'] != 'dark':
        raise LabError('exposure is not paused')
    if not 0 < box['spent'] < state['plan']['duration']:
        raise LabError('stored exposure has no resumable position')
    return {**box, 'phase': 'lit'}
