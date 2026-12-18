import json
import os
import re
import subprocess
from collections import defaultdict

from tqdm import tqdm

from tools.const import print_module, print_time, is_selected, DATA_DIR, CODE_DIR
from tools.utils import load_examples, get_related

RULES_DIR = f'{CODE_DIR}/data/rules'
TIMEOUT = 300
BATCH_SIZE = 16


def scan(roots, rules):
    command = ['semgrep', '--json', '--quiet', '--metrics=off', '--disable-version-check']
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
        cwe = r['extra'].get('metadata', {}).get('cwe')
        cwe_ids = sorted(set(re.findall(r'CWE-\d+', str(cwe))))
        lines = list(range(r['start']['line'], r['end']['line'] + 1))

        for root in roots:
            if r['path'].startswith(f'{root}/'):
                path = r['path'].removeprefix(f'{root}/')
                dst[root].append({'path': path, 'lines': lines, 'cwe_ids': cwe_ids})
    return dst


def get_keys(project, commit):
    src = f'{DATA_DIR}/git/dst/{project}/{commit}'

    dst = defaultdict(list)
    for key in os.listdir(src):
        if '.' in key:
            continue
        with open(f'{src}/{key}/place.json') as f:
            try:
                p = json.load(f)
                dst[p['path']].append((int(key), p['start'], p['end']))
            except Exception as e:
                print(e)
    return dst


def get_candidates(findings, keys, cwe_ids):
    dst = set()
    for c in findings:
        # if not set(c['cwe_ids']) & set(cwe_ids):
        #     continue

        for key, start, end in keys[c['path']]:
            for line in c['lines']:
                # semgrep lines are 1-based, place.json keeps 0-based tree-sitter rows
                if start <= line - 1 <= end:
                    dst.add(key)
    return dst


@print_time
def run_one(example, project, commit, rules):
    root = f'{DATA_DIR}/git/src/{project}/{commit}'
    findings = scan([root], rules).get(root, [])
    keys = get_keys(project, commit)
    candidates = get_candidates(findings, keys, example['cwe_ids'])
    print(f'{rules} rules candidates:', len(candidates))
    return list(candidates)


@print_module
def run_all(language, rules):
    examples = load_examples(f'{DATA_DIR}/res/{language}/related')
    src = {q['id']: q for q in examples}
    dst_dir = f'{DATA_DIR}/res/{language}/rules/{rules}'
    os.makedirs(dst_dir, exist_ok=True)

    roots = []
    for q in examples:
        for state in ['before', 'after']:
            root = f'{DATA_DIR}/git/src/{q["project"]}/{q[state]["commit"]}'
            if root not in roots:
                roots.append(root)

    findings = {}
    for i in tqdm(range(0, len(roots), BATCH_SIZE)):
        findings.update(scan(roots[i: i + BATCH_SIZE], rules))

    with open(f'{dst_dir}/results.csv', 'w') as f:
        for q in tqdm(examples):
            related = []
            for r in get_related(q):
                if r['id'] in src and is_selected(src[r['id']]):
                    related.append(src[r['id']])
            if not related:
                continue

            for state in ['before', 'after']:
                project = q['project']
                commit = q[state]['commit']
                keys = get_keys(project, commit)
                found = findings.get(f'{DATA_DIR}/git/src/{project}/{commit}', [])

                for r in related:
                    for key in get_candidates(found, keys, r['cwe_ids']):
                        f.write(','.join(map(str, (r['id'], q['id'], project, commit, state, key, 1))) + '\n')


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args.add_argument(
        "--rules",
        type=str,
        default="tbank"
    )

    args = args.parse_args()
    run_all(args.language, args.rules)
