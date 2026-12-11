"""Darkroom commands shared by local and HTTP consoles."""
from ..exposure import (awaken, collected_image, compare_receipt, contrast_at_pickup,
                        cycles, delivery, expose, exposure_fraction, idle, light_again,
                        pause_intervals, pickup_schedule, timing, work_left)
from ..film import LabError, key, material, picture_scope
from ..forecast import assay, classify, compare_assays, compare_cutoffs, forecast, observed_support, project_due, scan, sweep, visible_formats
from ..histogram import (canonical_coverage, cohort_identity, cut_origins, inspect_bins, inspect_reports, instrument,
                         support_sources,
                         matched_inputs, redundant_cuts, registered_report)
from ..permit import (active, allocation, approve, bound_plan, choice, compare_with_active, custody, estimated_pickup,
                      delivery_handoff, options, permit_for_resume, plan, recorded_deadline, verify_activation)
from ..vault import all_events, event_page, integrity, last_events, location, recorded_actions, selection
from .actions import EDITS, request_value


STATE_VIEWS = {'windows': options, 'active': active, 'allocation': allocation, 'handoff': delivery_handoff,
               'deadline': recorded_deadline, 'timing': timing, 'remaining': work_left,
               'image': collected_image, 'progress': exposure_fraction, 'delivery-time': pickup_schedule,
               'formats': visible_formats, 'custody': custody, 'bound-plan': bound_plan}
STATE_QUERIES = {'format-info': choice, 'observed': observed_support, 'verify-plan': verify_activation, 'compare-plan': compare_with_active,
                 'project-due': project_due, 'scan': scan, 'estimate-pickup': estimated_pickup,
                 'audit-forecast': assay, 'audit-series': compare_assays, 'compare-cutoffs': compare_cutoffs,
                 'compare-receipt': compare_receipt, 'contrast': contrast_at_pickup}
REPORT_QUERIES = {'forecast': forecast, 'classify': classify, 'sweep': sweep, 'cut': cut_origins,
                  'instrument': instrument, 'coverage-bin': inspect_bins, 'witnesses': support_sources}
REPORT_VIEWS = {'reports': inspect_reports, 'coverage': canonical_coverage, 'shared-cuts': redundant_cuts, 'cohort': cohort_identity}


class Workbench:
    def __init__(self, vault):
        self.vault = vault

    def run(self, film, operation, value=None):
        key(film)
        value = request_value(operation, value)
        with self.vault.in_film(film, operation in EDITS) as (state, commit, db):
            if operation == 'open':
                if state['material'] is not None:
                    raise LabError("film already has material")
                state['material'] = material(value)
                commit(operation, state['material'])
                return state['material']
            if state['material'] is None:
                raise LabError("film is not open")
            if operation == 'status':
                return state
            if operation == 'feed':
                if state['plan'] is not None:
                    raise LabError("activated plan freezes startup reports")
                item = registered_report(value)
                if item['lot'] != state['material']['lot']:
                    raise LabError("report names another frozen lot")
                entry, new = matched_inputs(state['reports'], item)
                if new:
                    state['reports'].append(entry)
                    commit(operation, entry)
                return entry
            if operation in STATE_VIEWS:
                return STATE_VIEWS[operation](state)
            if operation in STATE_QUERIES:
                return STATE_QUERIES[operation](state, value)
            if operation in REPORT_QUERIES:
                return REPORT_QUERIES[operation](state['reports'], value)
            if operation in REPORT_VIEWS:
                return REPORT_VIEWS[operation](state['reports'])
            if operation == 'events':
                return event_page(db, film)
            if operation == 'events-page':
                return selection(db, film, value)
            if operation == 'integrity':
                return integrity(db, state)
            if operation == 'actions':
                return recorded_actions(db, film)
            if operation == 'material':
                return picture_scope(state['material'])
            if operation == 'location':
                return location(db, film)
            if operation == 'event-index':
                return last_events(db, film)
            if operation == 'dark-cycle':
                return pause_intervals(all_events(db, film))
            if operation == 'lamp-cycle':
                return cycles(all_events(db, film))
            if operation == 'plan':
                return plan(state, value)
            if operation == 'commit-plan':
                prepared = approve(state, value)
                if state['plan'] not in (None, prepared):
                    raise LabError("the physical strip already has a different plan")
                if state['plan'] is None:
                    state['plan'] = prepared
                    commit(operation, prepared)
                return prepared
            if operation == 'pickup':
                if state['receipt'] is None:
                    acquired = delivery(state)
                    state['receipt'] = acquired
                    commit(operation, acquired)
                return state['receipt']
            if operation == 'resume':
                permit_for_resume(state)
                state['box'] = light_again(state)
            elif operation == 'wake':
                state['box'] = awaken(state, value)
            elif operation == 'expose':
                state['box'] = expose(state, value)
            elif operation == 'pause':
                state['box'] = idle(state, value)
            else:
                raise LabError("unknown darkroom action")
            commit(operation, state['box'])
            return state['box']
