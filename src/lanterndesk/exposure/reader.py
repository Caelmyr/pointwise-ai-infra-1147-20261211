"""Actual strip artifact read by the receiving light box."""
from ..film import LabError, pgm, pixels_for


def delivery(state):
    phase = state['box']['phase']
    if phase != 'ready':
        raise LabError("physical exposure is not ready")
    profile = state['plan']
    values = pixels_for(state['material']['pixels'], profile['format'])
    return {'film': state['film'], 'format': profile['format'], 'at': state['box']['now'],
            'width': len(values), 'pgm': pgm(values)}
