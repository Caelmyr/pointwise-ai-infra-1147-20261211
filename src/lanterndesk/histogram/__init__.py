"""Histogram ingest and observed support for one frozen lot."""
from .layout import cut_origins, cohort_identity, inspect_bins, inspect_reports, support_sources, instrument, intervals, matched_inputs
from .snapshot import anchors, canonical_coverage, redundant_cuts
from .snapshot import snapshot

registered_report = snapshot
