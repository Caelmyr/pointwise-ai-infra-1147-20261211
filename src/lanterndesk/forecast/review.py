"""Validate the structure of forecasts exchanged by the scheduling desk."""
from ..film import LabError, integer, object_keys
from ..histogram import anchors
from .admission import forecast, support_grade
from .diagnosis import probability


FORECAST_FIELDS = {'cutoff', 'certain', 'possible', 'total', 'eligible'}


def checked_forecast(data):
    object_keys(data, FORECAST_FIELDS)
    cutoff = integer(data['cutoff'], -10**9)
    population = integer(data['total'], 1)
    lower = integer(data['certain'], 0, population)
    upper = integer(data['possible'], lower, population)
    if type(data['eligible']) is not bool:
        raise LabError('forecast eligibility must be a boolean')
    expected = support_grade(lower, upper, population)['status'] == 'assured'
    if data['eligible'] != expected:
        raise LabError('eligibility does not match the reported lower support')
    return {'cutoff': cutoff, 'certain': lower, 'possible': upper,
            'total': population, 'eligible': expected}


def assay(state, submitted):
    report = checked_forecast(submitted)
    current = forecast(state['reports'], report['cutoff'])
    return {'film': state['film'], 'matches': current == report,
            'submitted': probability(report), 'current': probability(current),
            'current_status': support_grade(current['certain'], current['possible'], current['total']),
            'population_matches': report['total'] == current['total']}


def observed_support(state, time):
    cutoff = integer(time, -10**9)
    points, population = anchors(state['reports'])
    for observed, mass in points:
        if cutoff == observed or cutoff > points[-1][0]:
            return {'cutoff': cutoff, 'count': population if cutoff > points[-1][0] else mass,
                    'population': population, 'kind': 'exact'}
    if cutoff < 0:
        return {'cutoff': cutoff, 'count': 0, 'population': population, 'kind': 'exact'}
    return {'cutoff': cutoff, 'count': None, 'population': population, 'kind': 'unobserved-cut'}


def proof_display(row):
    checked = checked_forecast(row)
    return {'cutoff': checked['cutoff'], 'population': checked['total'],
            'possible': checked['possible'], 'certain': checked['certain'],
            **support_grade(checked['certain'], checked['possible'], checked['total']),
            **probability(checked)}


def compare_assays(state, submitted):
    if not isinstance(submitted, list) or not 1 <= len(submitted) <= 32:
        raise LabError('supply one to thirty-two forecasts for review')
    reviews = []
    last_cut = None
    population = None
    prior_lower = None
    prior_upper = None
    for raw in submitted:
        row = checked_forecast(raw)
        if population is None:
            population = row['total']
        if row['total'] != population:
            raise LabError('a review series must use a single denominator')
        cutoff, lower, upper = row['cutoff'], row['certain'], row['possible']
        if last_cut is not None:
            if cutoff <= last_cut:
                raise LabError('reviewed deadlines must be strictly increasing')
            if lower < prior_lower or upper < prior_upper:
                raise LabError('forecast support recedes at a later deadline')
        reviews.append({'cutoff': cutoff, **assay(state, row)})
        last_cut, prior_lower, prior_upper = cutoff, lower, upper
    matches = sum(entry['matches'] for entry in reviews)
    return {'film': state['film'], 'compared': len(reviews), 'matches': matches, 'points': reviews}
