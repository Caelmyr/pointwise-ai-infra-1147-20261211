"""A rehearsal produces the same durable artifacts as a regular order."""
from ..film import inspect


def run_demo(workbench, film):
    report = {'lot': 'rehearsal', 'count': 4}
    actions = [('open', {'lot': 'rehearsal', 'due': 8, 'pixels': [12, 220, 18, 30]}),
               ('feed', {**report, 'source': 'wide', 'bins': [{'upper': 4, 'count': 3},
                                                             {'upper': 6, 'count': 1}]}),
               ('feed', {**report, 'source': 'zoom', 'bins': [{'upper': 2, 'count': 3},
                                                             {'upper': 6, 'count': 1}]})]
    for verb, value in actions:
        workbench.run(film, verb, value)
    proposed = workbench.run(film, 'plan', 'full')
    workbench.run(film, 'commit-plan', proposed)
    workbench.run(film, 'wake', 2)
    workbench.run(film, 'expose', 5)
    article = workbench.run(film, 'pickup')
    return {'plan': proposed, 'receipt': article, 'readback': inspect(article),
            'timing': workbench.run(film, 'timing')}
