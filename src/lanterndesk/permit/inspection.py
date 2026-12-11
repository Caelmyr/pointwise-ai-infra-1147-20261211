"""Describe and validate the physical scope of one activated job."""
from hashlib import sha256
from json import dumps

from .approval import approve


def plan_key(asset):
    ordered = dumps(asset, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return sha256(ordered.encode('ascii')).hexdigest()


def verification(state, doc):
    checked = approve(state, doc)
    return {'film': state['film'], 'format': checked['format'], 'digest': plan_key(checked),
            'active': state['plan'] == checked, 'due': checked['due']}


def active(state):
    job = state['plan']
    if job is None:
        return {'film': state['film'], 'active': False}
    return {'film': state['film'], 'active': True, 'format': job['format'],
            'lot': job['lot'], 'due': job['due'], 'proof': job['proof'], 'digest': plan_key(job)}


def allocation(state):
    current = state['plan']
    box = state['box']
    if current is None:
        return {'film': state['film'], 'reserved': False, 'ready': False}
    due = current['due']
    return {'film': state['film'], 'reserved': True, 'format': current['format'],
            'exposure_budget': current['duration'], 'due': due, 'at': box['now'],
            'ready': box['phase'] == 'ready', 'deadline_left': due - box['now']}


def compare_with_active(state, candidate):
    confirmed = approve(state, candidate)
    installed = state['plan']
    fields = ('film', 'lot', 'format', 'due', 'duration', 'proof')
    details = {}
    if installed:
        for field in fields:
            if installed[field] != confirmed[field]:
                details[field] = {'active': installed[field], 'candidate': confirmed[field]}
    return {'matches': installed == confirmed, 'active_digest': plan_key(installed) if installed else None,
            'different_fields': details, 'candidate_digest': plan_key(confirmed), 'film': state['film']}


def verify_activation(state, candidate):
    reply = verification(state, candidate)
    material = state['material']
    return {**reply, 'material_lot': material['lot'], 'reserved': state['plan'] is not None,
            'matches_lot': material['lot'] == candidate['lot'], 'report_count': len(state['reports'])}


def bound_plan(state):
    installed = state['plan']
    if installed is None:
        return {'film': state['film'], 'bound': False, 'plan': None}
    return {'film': state['film'], 'bound': True, 'plan': installed, 'plan_digest': plan_key(installed)}
