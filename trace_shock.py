'''Trace a maintainability shock to the code: measure two commits of a Git repository with Sokrates and show
what changed between them.

Use it on the two commits around a suspected change (for example a commit and its parent, `abc123^ abc123`)
or on the commits of two scans. It reports the lines of main code, the share of duplicated code, how the code
is spread over function sizes and over function complexity, and the longest and most complex functions that
changed. These are the measures behind the unit size, unit complexity and duplication parts of a
maintainability score, so they show which code moved a score.

    python3 trace_shock.py REPO COMMIT_BEFORE COMMIT_AFTER [--jar sokrates.jar] [--duplication] [--full-tree]

REPO is a local clone; it is only read (git archive, ls-tree, cat-file), never checked out. Needs Java and the
Sokrates jar (https://github.com/zeljkoobrenovic/sokrates), given with --jar or the SOKRATES_JAR variable.
Results are cached in .sokrates_cache/ in the current folder.

--full-tree copies every file of a commit. Use it for repositories whose .gitattributes marks folders as
export-ignore, which git archive leaves out.
'''
import argparse
import gzip
import json
import os
import subprocess
import tempfile
from pathlib import Path

BANDS = ['negligible', 'low', 'medium', 'high', 'veryHigh']
SIZE_LABELS = ['1-10', '11-20', '21-50', '51-100', '101+']           # lines per function
COMPLEXITY_LABELS = ['1-5', '6-10', '11-25', '26-50', '51+']         # McCabe index per function


def git(repo, *args, binary=False):
    r = subprocess.run(['git', '-c', 'core.quotepath=off', *args], cwd=repo, capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode('utf-8', 'replace')


def extract(repo, commit, dest, full_tree=False):
    '''Writes the files of a commit to dest without touching the working tree of the clone.'''
    if not full_tree:
        tar = git(repo, 'archive', commit, binary=True)
        subprocess.run(['tar', '-x', '-C', str(dest)], input=tar, check=True)
        return
    entries = []
    for line in git(repo, 'ls-tree', '-r', '-z', commit, binary=True).split(b'\0'):
        if not line:
            continue
        meta, path = line.split(b'\t', 1)
        mode, kind, sha = meta.split()
        if kind == b'blob':
            entries.append((mode, sha.decode(), path.decode('utf-8', 'replace')))
    with tempfile.TemporaryFile() as ids:
        ids.write(''.join(f'{sha}\n' for _, sha, _ in entries).encode())
        ids.seek(0)
        out = subprocess.run(['git', 'cat-file', '--batch'], cwd=repo, stdin=ids, capture_output=True, check=True).stdout
    pos = 0
    for mode, sha, path in entries:
        header_end = out.index(b'\n', pos)
        size = int(out[pos:header_end].split()[2])
        data = out[header_end + 1:header_end + 1 + size]
        pos = header_end + 1 + size + 1
        target = Path(dest) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if mode == b'120000':
            try:
                os.symlink(data.decode(), target)
            except OSError:
                pass
        else:
            target.write_bytes(data)


def measure(repo, commit, jar, duplication=False, full_tree=False, cache='.sokrates_cache'):
    '''Sokrates (default settings) on one commit; returns its analysisResults.json as a dict.'''
    sha = git(repo, 'rev-parse', commit).strip()
    key = f"{Path(repo).resolve().name}_{sha}_{'dup' if duplication else 'nodup'}{'_full' if full_tree else ''}"
    f = Path(cache) / f'{key}.json.gz'
    if f.exists():
        return json.load(gzip.open(f, 'rt'))
    with tempfile.TemporaryDirectory() as w:
        w = Path(w)
        (w / 'src').mkdir()
        (w / 'conf').mkdir()
        extract(repo, sha, w / 'src', full_tree)
        conf_file = w / 'conf' / 'config.json'
        subprocess.run(['java', '-Xmx3g', '-jar', jar, 'init', '-srcRoot', str(w / 'src'), '-confFile', str(conf_file)],
                       capture_output=True, check=True)
        conf = json.load(open(conf_file))
        conf['analysis'].update({'skipDuplication': not duplication, 'skipCorrelations': True, 'skipDependencies': True,
                                 'saveSourceFiles': False, 'saveCodeFragments': False})
        json.dump(conf, open(conf_file, 'w'), indent=2)
        subprocess.run(['java', '-Xmx3g', '-jar', jar, 'generateReports', '-confFile', str(conf_file),
                        '-outputFolder', str(w / 'out')], capture_output=True, check=True)
        result = json.load(open(w / 'out' / 'data' / 'analysisResults.json'))
    f.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(f, 'wt') as g:
        json.dump(result, g)
    return result


def summary(d):
    '''The measures that matter for a maintainability score, from one Sokrates result.'''
    u = d['unitsAnalysisResults']
    size = u['unitSizeRiskDistribution']
    cx = u['conditionalComplexityRiskDistribution']
    dup = d.get('duplicationAnalysisResults', {}).get('overallDuplication', {}).get('duplicationPercentage')
    return {'lines of main code': d['mainAspectAnalysisResults']['linesOfCode'],
            'duplicated code (%)': None if dup is None else round(dup, 2),
            **{f'lines in functions of {lab} lines': size[f'{b}RiskValue'] for b, lab in zip(BANDS, SIZE_LABELS)},
            **{f'lines in functions of complexity {lab}': cx[f'{b}RiskValue'] for b, lab in zip(BANDS, COMPLEXITY_LABELS)}}


def units(d):
    '''(file, function) -> (lines, McCabe index), for the 50 longest and 50 most complex functions.'''
    out = {}
    for lst in ['longestUnits', 'mostComplexUnits']:
        for x in d['unitsAnalysisResults'][lst]:
            out[(x['sourceFile']['relativePath'].removeprefix('src/'), x['shortName'])] = (x['linesOfCode'], x['mcCabeIndex'])
    return out


def changed_units(a, b, n=10):
    '''Functions among the longest or most complex whose size or complexity changed, largest first.
    A function only "appears" or "disappears" here when it enters or leaves these top-50 lists.'''
    ua, ub = units(a), units(b)
    rows = [(k, ua.get(k), ub.get(k)) for k in set(ua) | set(ub) if ua.get(k) != ub.get(k)]
    rows.sort(key=lambda r: -max((r[1] or (0, 0))[1], (r[2] or (0, 0))[1]))
    return rows[:n]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('repo')
    ap.add_argument('before')
    ap.add_argument('after')
    ap.add_argument('--jar', default=os.environ.get('SOKRATES_JAR'))
    ap.add_argument('--duplication', action='store_true', help='also measure duplication (slower)')
    ap.add_argument('--full-tree', action='store_true', help='copy every file, ignoring export-ignore')
    a = ap.parse_args()
    if not a.jar:
        ap.error('give the Sokrates jar with --jar or SOKRATES_JAR')
    before = measure(a.repo, a.before, a.jar, a.duplication, a.full_tree)
    after = measure(a.repo, a.after, a.jar, a.duplication, a.full_tree)
    sb, sa = summary(before), summary(after)
    print(f'{"":44s}{a.before[:14]:>14s}{a.after[:14]:>14s}{"change":>10s}')
    for k in sb:
        if sb[k] is None:
            continue
        f = (lambda v: f'{v:,}') if isinstance(sb[k], int) else (lambda v: f'{v:.2f}')
        g = (lambda v: f'{v:+,}') if isinstance(sb[k], int) else (lambda v: f'{v:+.2f}')
        print(f'{k:44s}{f(sb[k]):>14s}{f(sa[k]):>14s}{g(sa[k] - sb[k]):>10s}')
    rows = changed_units(before, after)
    if rows:
        print('\nLongest or most complex functions that changed (lines, complexity):')
        for (path, name), x, y in rows:
            print(f'  {path}  {name}: {x or "not in the top 50"} -> {y or "not in the top 50"}')


if __name__ == '__main__':
    main()
