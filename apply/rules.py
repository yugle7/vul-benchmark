import json
import os
import re
import subprocess
from collections import defaultdict

from tqdm import tqdm

from tools.const import print_module, print_time, is_selected, DATA_DIR
from tools.utils import load_examples, get_related

RULES = ['tbank', 'community']
RULES_DIR = f'{os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}/data/rules'
TIMEOUT = 300
BATCH_SIZE = 16


def scan(roots):
    command = ['semgrep', '--json', '--quiet', '--metrics=off', '--disable-version-check']
    for rules in RULES:
        command += ['--config', f'{RULES_DIR}/{rules}']

    try:
        res = subprocess.run(command + roots, capture_output=True, text=True, timeout=TIMEOUT * len(roots))
    except subprocess.TimeoutExpired:
        print('semgrep timeout:', roots)
        return {}
    if not res.stdout:
        raise RuntimeError(res.stderr)

    dst = defaultdict(list)
    for r in json.loads(res.stdout)['results']:
        root = next(root for root in roots if r['path'].startswith(f'{root}/'))
        dst[root].append({
            'path': r['path'].removeprefix(f'{root}/'),
            'lines': list(range(r['start']['line'], r['end']['line'] + 1)),
            'cwe_ids': sorted(set(re.findall(r'CWE-\d+', str(r['extra'].get('metadata', {}).get('cwe'))))),
        })
    return dst


def get_keys(project, commit):
    src = f'{DATA_DIR}/git/dst/{project}/{commit}'

    dst = defaultdict(list)
    for key in os.listdir(src):
        if '.' in key:
            continue
        with open(f'{src}/{key}/place.json') as f:
            p = json.load(f)
            dst[p['path']].append((int(key), p['start'], p['end']))
    return dst


def get_candidates(findings, keys, cwe_ids):
    # semgrep lines are 1-based, place.json keeps 0-based tree-sitter rows
    return {key for c in findings if set(c['cwe_ids']) & set(cwe_ids)
            for key, start, end in keys[c['path']] if any(start <= l - 1 <= end for l in c['lines'])}


@print_time
def run_one(example, project, commit):
    root = f'{DATA_DIR}/git/src/{project}/{commit}'
    candidates = get_candidates(scan([root]).get(root, []), get_keys(project, commit), example['cwe_ids'])
    print('rules candidates:', len(candidates))
    return list(candidates)


@print_module
def run_all(language):
    examples = load_examples(f'{DATA_DIR}/res/{language}/related')
    src = {q['id']: q for q in examples}
    dst_dir = f'{DATA_DIR}/res/{language}/rules'
    os.makedirs(dst_dir, exist_ok=True)

    roots = list(dict.fromkeys(f'{DATA_DIR}/git/src/{q["project"]}/{q[state]["commit"]}'
                               for q in examples for state in ['before', 'after']))
    findings = {}
    for i in tqdm(range(0, len(roots), BATCH_SIZE)):
        findings.update(scan(roots[i: i + BATCH_SIZE]))

    with open(f'{dst_dir}/results.csv', 'w') as f:
        for q in tqdm(examples):
            related = [src[r['id']] for r in get_related(q) if r['id'] in src and is_selected(src[r['id']])]
            if not related:
                continue

            for state in ['before', 'after']:
                project, commit = q['project'], q[state]['commit']
                keys = get_keys(project, commit)

                for r in related:
                    for key in get_candidates(findings.get(f'{DATA_DIR}/git/src/{project}/{commit}', []), keys, r['cwe_ids']):
                        f.write(','.join(map(str, (r['id'], q['id'], project, commit, state, key, 1))) + '\n')


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
    run_all(args.language)
