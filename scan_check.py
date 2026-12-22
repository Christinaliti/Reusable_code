'''Check that Maintainability Cloud scans follow the code in Git.

For every scan it takes the newest commit before the scan day (or the last commit of the main line, with
--first-parent), measures the size of the code at that commit (the code files, without tests,
documentation and examples) and compares it with the volume that Maintainability Cloud scanned. It flags:

  * repeated scan: every value equals the scan before, although the code changed by more than 0.1%
    (a stuck scan);
  * volume jump: the scanned volume moves by more than 2% of the code base beyond what the change in the
    code explains (at the project's usual lines per kB of code), and by at least 500 lines. A jump can be a real change in the kind
    of code (for example much generated code), so check it; a jump that is undone within the next two
    scans ("reverses") is almost always a scan problem: another branch, another part of the repository,
    or a partial scan.

A shock in a flagged month is probably not a change in the code. In the thesis this found the branch
switching of Salt and a scan of Terraform (July 2025) with about 9,000 lines too few.

    python3 scan_check.py EXPORT.csv REPO [--branch origin/main] [--repo-name NAME] [--last 84] [--first-parent]

EXPORT.csv is a semicolon-separated Maintainability Cloud export; --repo-name selects one repository in a
portfolio export. The clone is only read. Writes scan_check_<repo>.csv next to the export.
'''
import argparse
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

CODE = re.compile(r'\.(py|java|kt|scala|groovy|js|jsx|mjs|ts|tsx|vue|go|rs|c|h|cc|cpp|cxx|hpp|hh|cs|rb|php|'
                  r'swift|m|mm|sql|sh|ps1|psm1|lua|pl|pm|tcl|r)$', re.I)
NOT_CODE = re.compile(r'(^|/)(tests?|testing|__tests__|spec|specs|testdata|fixtures?|docs?|documentation|'
                      r'examples?|samples?|benchmarks?)(/|$)|(^|/)test_[^/]*$|_test\.[a-z]+$|'
                      r'\.(spec|test)\.[jt]sx?$|Tests?\.(java|kt|scala|cs)$', re.I)
JUMP = 0.02          # unexplained change in scanned volume, as a share of the volume before ...
JUMP_MIN = 500       # ... and at least this many lines
MC_VALUES = ['score_maintainability', 'score_volume', 'score_duplication', 'score_unit_size',
             'score_unit_complexity', 'score_test_ratio', 'score_file_size', 'volume_py']


def git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def code_kb(repo, commit):
    total = 0
    for line in git(repo, 'ls-tree', '-r', '-l', commit).splitlines():
        meta, _, path = line.partition('\t')
        parts = meta.split()
        if len(parts) == 4 and parts[1] == 'blob' and parts[3].isdigit() and CODE.search(path) \
                and not NOT_CODE.search(path):
            total += int(parts[3])
    return total / 1000


def check_scans(df, repo, branch='HEAD', first_parent=False):
    '''One row per scan of an export (oldest first), with the two flags.'''
    rule = ['--first-parent'] if first_parent else []
    sizes, rows = {}, []
    for _, r in df.iterrows():
        day = f'{r.measurement_date:%Y-%m-%d} 23:59:59'
        c = git(repo, 'rev-list', '-1', *rule, f'--before={day}', branch)
        c = c.strip()
        if c not in sizes:
            sizes[c] = code_kb(repo, c)
        rows.append({'scan': f'{r.measurement_date:%Y-%m-%d}', 'commit': c[:12],
                     'code_kb': sizes[c], 'scanned_lines': r.volume_py * 7500,
                     'score': r.score_maintainability})
    out = pd.DataFrame(rows)
    # volume jump: the scanned lines change more than the code explains
    out['lines_per_kb'] = out['scanned_lines'] / out['code_kb']
    usual = out['lines_per_kb'].median()
    out['unexplained_lines'] = (out['scanned_lines'].diff()
                                - usual * out['code_kb'].diff())
    limit = np.maximum(JUMP * out['scanned_lines'].shift(), JUMP_MIN)
    out['volume_jump'] = (out['unexplained_lines'].abs() > limit).fillna(False)
    # ... that is undone within the next two scans
    u = out['unexplained_lines'].fillna(0).to_numpy()
    out['reverses'] = [bool(out['volume_jump'].iloc[i])
                       and any(abs(u[i:j + 1].sum()) < 0.3 * abs(u[i])
                               for j in (i + 1, i + 2) if j < len(u))
                       for i in range(len(u))]
    # repeated scan: every value as before, although the code changed
    v = df[MC_VALUES].to_numpy(float)
    unchanged = np.isclose(v[1:], v[:-1], rtol=0, atol=1e-12).all(axis=1)
    same = np.r_[False, unchanged]
    grew = out['code_kb'].diff().abs() > np.maximum(1.0, 0.001 * out['code_kb'])
    out['repeated_scan'] = same & grew.to_numpy()
    out['score_change'] = out['score'].diff()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('export')
    ap.add_argument('repo')
    ap.add_argument('--branch', default='HEAD')
    ap.add_argument('--repo-name')
    ap.add_argument('--last', type=int)
    ap.add_argument('--first-parent', action='store_true')
    a = ap.parse_args()

    df = pd.read_csv(a.export, sep=';')
    if a.repo_name:
        df = df[df['repo_name'] == a.repo_name]
    df = df.dropna(subset=['score_maintainability'])
    df['measurement_date'] = pd.to_datetime(df['measurement_date'])
    df = df.sort_values('measurement_date').reset_index(drop=True)
    if a.last:
        df = df.tail(a.last).reset_index(drop=True)
    out = check_scans(df, a.repo, a.branch, a.first_parent)

    name = a.repo_name or Path(a.repo).resolve().name
    path = Path(a.export).with_name(f'scan_check_{name}.csv')
    out.round(4).to_csv(path, index=False)
    flagged = out[out['volume_jump'] | out['repeated_scan']]
    print(f'{name}: {len(out)} scans, {int(out["volume_jump"].sum())} volume jumps '
          f'({int(out["reverses"].sum())} reversed), '
          f'{int(out["repeated_scan"].sum())} repeated scans; all scans in {path}')
    if len(flagged):
        print(flagged[['scan', 'commit', 'scanned_lines', 'code_kb', 'unexplained_lines', 'score_change',
                       'volume_jump', 'reverses', 'repeated_scan']].round(3).to_string(index=False))


if __name__ == '__main__':
    main()
