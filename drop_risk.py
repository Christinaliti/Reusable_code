'''The drop-risk model of the thesis (SQ5): the chance that a project's maintainability score falls by more
than 0.05 points within the next three months, from its last seven monthly scores.

The model is a logistic regression fitted on 1,286 project-months of 35 open-source projects. On projects
it had not seen it ranks months better than chance but weakly (AUC 0.66): use it to decide which projects
to look at first, not as a forecast. About 7% of all months were followed by such a drop.

    from drop_risk import drop_risk
    drop_risk(scores)          # scores: the monthly scores, oldest first (at least 7)
'''
import numpy as np

# fitted coefficients of the thesis (Table: the fitted SQ5 model), in the units
# of the inputs below
INTERCEPT = 0.2694833875176399
TURBULENCE = 1.4187210492931663    # per unit of log10(turbulence + 0.001)
TREND = 0.3506268439124531         # per point of change over six months


def drop_risk(scores):
    '''Risk (0 to 1) of a drop of more than 0.05 points within three months.'''
    s = np.asarray(scores, dtype=float)[-7:]
    if len(s) < 7 or np.isnan(s).any():
        raise ValueError('needs the last 7 monthly scores, without gaps')
    turbulence = np.abs(np.diff(s)).mean()      # how much the score moves
    trend = s[-1] - s[0]                        # change over six months
    z = INTERCEPT + TURBULENCE * np.log10(turbulence + 0.001) + TREND * trend
    return 1 / (1 + np.exp(-z))
