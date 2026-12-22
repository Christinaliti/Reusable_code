'''Runs the shock rule and the drop-risk model on the synthetic example exports in example_data/.

    python3 example_data/make_example_data.py      # once
    python3 example.py
'''
from pathlib import Path

import pandas as pd

from drop_risk import drop_risk
from shock_rule import shock_rule

HERE = Path(__file__).resolve().parent

for f in sorted((HERE / 'example_data').glob('*_SYNTHETIC.csv')):
    df = pd.read_csv(f, sep=';', parse_dates=['measurement_date']).sort_values('measurement_date').reset_index(drop=True)
    df['shock'] = shock_rule(df['score_maintainability'])
    df['change'] = df['score_maintainability'].diff()
    shocks = df[df['shock']]
    risk = drop_risk(df['score_maintainability'])
    print(f"{df['project'].iloc[0]}: {len(df)} months, {len(shocks)} shocks "
          f"({(shocks['change'] < 0).sum()} drops, {(shocks['change'] > 0).sum()} rises); "
          f"risk of a drop of more than 0.05 points in the next 3 months: {risk:.0%}")
    for _, r in shocks.iterrows():
        print(f"    {r['measurement_date']:%Y-%m}  {r['change']:+.3f}")
