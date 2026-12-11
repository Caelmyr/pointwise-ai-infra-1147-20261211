"""Command argument types shared by both transports."""
from ..film import LabError, integer, key, mode


DOCUMENTS = {'open', 'feed', 'commit-plan', 'verify-plan', 'events-page', 'compare-receipt',
             'audit-forecast', 'audit-series', 'compare-cutoffs', 'sweep', 'compare-plan', 'project-due', 'scan', 'coverage-bin'}
COUNTS = {'forecast', 'wake', 'expose', 'pause', 'cut', 'observed', 'classify', 'contrast', 'estimate-pickup', 'witnesses'}
TEXT = {'instrument', 'format-info'}
PLAIN = {'status', 'pickup', 'resume', 'reports', 'coverage', 'shared-cuts', 'windows',
         'active', 'allocation', 'timing', 'remaining', 'handoff', 'deadline', 'image', 'events',
         'integrity', 'actions', 'lamp-cycle', 'dark-cycle', 'progress', 'delivery-time', 'formats',
         'custody', 'bound-plan', 'cohort', 'material', 'location', 'event-index'}
COMMANDS = DOCUMENTS | COUNTS | TEXT | PLAIN | {'plan'}
EDITS = {'open', 'feed', 'commit-plan', 'wake', 'expose', 'pause', 'resume', 'pickup'}


def request_value(operation, payload):
    if operation not in COMMANDS:
        raise LabError('unknown darkroom action')
    if operation in COUNTS:
        return integer(payload, -10**9)
    if operation in TEXT:
        return key(payload)
    if operation == 'plan' and payload is not None:
        return mode(payload)
    if operation in PLAIN and payload is not None:
        raise LabError('this action takes no value')
    return payload
