'''Writes SYNTHETIC example exports, so that the tools can be tried without real data.

The numbers are made up: random walks with a few sudden jumps, drawn from round parameters chosen by hand.
They are not taken from, fitted to or scaled from any real project or from Maintainability Cloud. Only the
layout is that of a monthly Maintainability Cloud export (semicolon-separated, one row per scan), so that the
same code runs on real exports.

    python3 example_data/make_example_data.py
'''
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SUBS = ['score_volume', 'score_duplication', 'score_unit_size', 'score_unit_complexity', 'score_test_ratio', 'score_file_size']
# name: (months, start score, usual monthly move, chance of a jump per month, start size in person-years)
PROJECTS = {'synthetic_calm': (48, 4.0, 0.003, 0.05, 10.0),
            'synthetic_busy': (60, 3.0, 0.010, 0.10, 40.0),
            'synthetic_mixed': (36, 2.5, 0.006, 0.08, 20.0)}


def project(name, months, start, move, p_jump, size, rng):
    steps = rng.normal(0, move, months)
    jumps = rng.random(months) < p_jump
    steps[jumps] += rng.choice([-1, 1], jumps.sum()) * rng.uniform(0.05, 0.25, jumps.sum())
    steps[0] = 0
    score = np.clip(start + np.cumsum(steps), 0.5, 5.5)
    df = pd.DataFrame({'measurement_date': pd.date_range('2020-01-28', periods=months, freq='MS') + pd.Timedelta(days=27),
                       'score_maintainability': score.round(4)})
    for i, s in enumerate(SUBS):
        offset = rng.uniform(-1.0, 1.0)
        df[s] = np.clip(score + offset + np.cumsum(rng.normal(0, move, months)), 0.5, 5.5).round(4)
    growth = rng.normal(0.005, 0.01, months)
    growth[jumps] += rng.uniform(-0.1, 0.1, jumps.sum())
    df['volume_py'] = (size * np.exp(np.cumsum(growth))).round(3)
    df.insert(0, 'project', name)
    return df


def main():
    rng = np.random.default_rng(2026)
    for name, args in PROJECTS.items():
        out = HERE / f'{name}_SYNTHETIC.csv'
        project(name, *args, rng).to_csv(out, sep=';', index=False, date_format='%Y-%m-%d')
        print('wrote', out.name)


if __name__ == '__main__':
    main()
