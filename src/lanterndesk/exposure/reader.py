"""Actual strip artifact read by the receiving light box."""
from ..film import LabError, pgm, pixels_for


def delivery(state):
    phase = state['box']['phase']
    if phase != 'ready':
        raise LabError("physical exposure is not ready")
    profile = state['plan']
    values = pixels_for(state['material']['pixels'], profile['format'])
    at = state['box']['now']
    due = state['material']['due']
    if at > due:
        # The plan evidence only justifies the schedule at activation; the
        # actual completion stamp is the only thing the receiving desk signs.
        raise LabError(
            f"actual completion grid {at} is after receiving window due {due}; "
            "late artifact cannot be signed for")
    return {'film': state['film'], 'format': profile['format'], 'at': at,
            'width': len(values), 'pgm': pgm(values)}
