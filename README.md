# Maintainability shocks: reusable code

Four small tools from the bachelor thesis *Understanding Maintainability Shocks* (Christina Liti, Vrije
Universiteit Amsterdam, 2026). The thesis studied the monthly maintainability scores of 35 open-source
projects and asked whether sudden changes in the score (*shocks*) can be seen coming. These tools let you
do the same on your own data: find the shocks, rank the risk of a drop, check that the scans measured the
right code, and trace a shock to the commit that caused it.

This folder contains **no real measurement data**. See [Data and privacy](#data-and-privacy).

| Tool | Question it answers | Input | Needs |
|---|---|---|---|
| `shock_rule.py` | Which months are shocks? | a project's monthly scores | numpy |
| `drop_risk.py` | How likely is a drop of more than 0.05 points in the next three months? | the last 7 monthly scores | numpy |
| `scan_check.py` | Did each scan measure the code that was in Git? | a monthly export and a Git clone | pandas, Git |
| `trace_shock.py` | Which code changed the score? | a Git clone and two commits | Git, Java, Sokrates |

    pip install -r requirements.txt

## Try it on the example data

    python3 example_data/make_example_data.py     # writes three synthetic exports
    python3 example.py                            # shocks and drop risk for each of them

The example exports are **synthetic**: made-up random walks with a few jumps, in the layout of a monthly
export. They only show how the tools are called; their numbers mean nothing.

## Input format

A monthly export is a semicolon-separated file with one row per scan. The tools use these columns:

| Column | Used by | Meaning |
|---|---|---|
| `measurement_date` | all | date of the scan |
| `score_maintainability` | all | the overall score (higher is better) |
| `score_volume`, `score_duplication`, `score_unit_size`, `score_unit_complexity`, `score_test_ratio`, `score_file_size` | `scan_check.py` | the six sub-scores (to find scans that repeat the previous one) |
| `volume_py` | `scan_check.py` | size of the main code in person-years (about 7,500 lines each) |
| `repo_name` | `scan_check.py --repo-name` | only for an export with several repositories |

## 1. Find the shocks: `shock_rule.py`

    import pandas as pd
    from shock_rule import shock_rule

    df = pd.read_csv('export.csv', sep=';').sort_values('measurement_date')
    df['shock'] = shock_rule(df['score_maintainability'])

A month is a shock when its change in score is more than twice the usual movement of that project. The
usual movement is the robust spread (based on the median) of the project's seven monthly changes that end
two months earlier, with a lower limit. A second jump in the same direction within two months counts as
the same shock. Because the bar depends on the project's own history, a calm project and a turbulent
project are each judged against themselves. The first nine scans of a project cannot be tested.

## 2. The risk of a drop: `drop_risk.py`

    from drop_risk import drop_risk
    drop_risk(df['score_maintainability'])     # a number from 0 to 1

The logistic regression of the thesis. It uses two inputs from the last seven scores: *turbulence*, the
average size of the last six monthly changes, and *trend*, the change over those six months. Only
turbulence carries a signal. In the thesis it ranked months better than chance but weakly (AUC 0.66 on
projects it had not seen): use it to decide which projects to look at first, not as a forecast.

## 3. Check the scans against the code: `scan_check.py`

    python3 scan_check.py export.csv path/to/clone --branch origin/main

For every scan it finds the commit of the scan day, measures the size of the code at that commit and
compares it with the scanned volume. It flags **repeated scans** (all values equal the scan before
although the code changed) and **volume jumps** (the scanned volume moves by more than 2% beyond what the
code explains). A jump that is undone within two scans is almost always a scan problem, such as another
branch or part of the repository. A shock in a flagged month is probably not a change in the code.

From Python: `check_scans(df, repo, branch)` returns the same table for an export already loaded in pandas.

## 4. Trace a shock to the code: `trace_shock.py`

    python3 trace_shock.py path/to/clone abc1234^ abc1234 --duplication --jar sokrates.jar

Measures two commits with [Sokrates](https://github.com/zeljkoobrenovic/sokrates) and prints what changed:
lines of main code, duplicated code, how the code is spread over function sizes and complexities, and the
longest or most complex functions that changed. Typical use: find the largest commit between the two scans
of a shock, then compare it with its parent (`abc1234^`). If that commit explains the change in the
measures, you have found the cause. Example output, for a refactoring in the public Poetry repository:

    duplicated code (%)                                   7.71          7.08     -0.63
    lines in functions of complexity 51+                   401           174      -227
    src/poetry/console/commands/show.py  def handle(): (227, 58) -> (189, 49)

The clone is only read, never checked out. Use `--full-tree` for repositories that mark folders as
`export-ignore` in `.gitattributes`, because `git archive` leaves those folders out.

## Data and privacy

The thesis used scores from Maintainability Cloud, a product of Claroview ApS. That data, and anything
that could rebuild it, is **not** in this folder:

* no scores, sub-scores, size or debt values of any project, and no datasets derived from them;
* no list of the projects that Claroview monitors, and no exports from Claroview's own portfolio;
* no model that reproduces how Maintainability Cloud computes its scores;
* no names, paths or settings of the computers the thesis was run on.

The only data here is synthetic. The only numbers that come from the thesis are the three coefficients
of `drop_risk.py`, which are printed in the thesis itself. Researchers who want the real data should contact
Claroview. The code itself does not depend on Maintainability Cloud: any monthly score series in the same
layout works.

## Licence

No licence has been chosen yet. Until one is added, ask the author before reusing the code.
