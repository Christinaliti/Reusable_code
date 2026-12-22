'''The shock rule of the thesis in one short function, for reuse on any monthly score series.

It flags exactly the same months as the detector of the thesis (the 279 shocks of its 35 projects).

    from shock_rule import shock_rule
    shocks = shock_rule(df['score_maintainability'])     # True where a month is a shock
'''
import numpy as np


def shock_rule(score, k=2.0, window=7, lag=2, cooldown=2):
    '''Shocks in one project's monthly maintainability scores (oldest first).'''
    # monthly changes; the first one is undefined
    d = np.diff(np.asarray(score, dtype=float), prepend=np.nan)
    # the lowest bar a project can get: the 25th percentile of its changes
    moves = np.abs(d[(d != 0) & ~np.isnan(d)])
    floor = np.percentile(moves, 25) if len(moves) else 0.0
    shock = np.zeros(len(d), dtype=bool)
    last = {True: -99, False: -99}        # month of the last shock up / down
    for t in range(lag + window, len(d)):
        # the 7 changes that end 2 months before month t, and their spread
        base = d[t - lag - window + 1:t - lag + 1]
        mad = np.median(np.abs(base - np.median(base)))
        sigma = max(1.4826 * mad, floor)
        up = bool(d[t] > 0)
        # a shock: unusually large, and not just after a shock in this direction
        if abs(d[t]) > k * sigma and t - last[up] > cooldown:
            shock[t], last[up] = True, t
    return shock
