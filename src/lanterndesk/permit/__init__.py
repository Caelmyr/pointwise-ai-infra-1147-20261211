"""Activation and custody of a single physical plan."""
from .approval import approve, permit_for_resume, plan
from .handoff import choice, custody, estimated_pickup, handoff, options, recorded_deadline
from .inspection import active, allocation, bound_plan, compare_with_active, verify_activation, plan_key, verification

delivery_handoff = handoff
