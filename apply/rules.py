import json
import os
import re

from collections import defaultdict
from tqdm import tqdm

import subprocess

from tools.const import print_module, DATA_DIR, print_time
from tools.utils import load_examples, save_example, mkdir

RULES = 'tbank'

CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def in_place(lines, start, end) -> bool:
    """Whether any semgrep line is inside a function.

    semgrep lines are 1-based, but place.json keeps the 0-based tree-sitter rows
    (the same ones get_snippet uses to index the file's lines)."""
    return any(start <= l - 1 <= end for l in lines)


def add_key(dst, candidates):
    for key in os.listdir(dst):
        with open(f'{dst}/{key}/place.json') as f:
            p = json.load(f)
            for c in candidates:
                if c['path'] != p['path']:
                    continue
                if in_place(c['lines'], p['start'], p['end']):
                    c['key'] = int(key)
    return candidates


def get_config(rules: str, root: str) -> str:
    if os.path.isabs(rules) and os.path.exists(rules):
        return rules
    if os.path.exists(rules):
        return os.path.abspath(rules)
    path = os.path.join(root, 'data', 'rules', rules)
    if os.path.exists(path):
        return path
    return rules


def scan(roots, candidates, rules, timeout=300):
    config = get_config(rules, CODE_DIR)

    command = [
        'semgrep', '--config', config, '--json', '--quiet',
        '--metrics=off', '--disable-version-check',
    ]
    command += list(roots)

    res = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    # Semgrep still prints a JSON document for many non-fatal exit codes.
    try:
        results = json.loads(res.stdout).get('results', [])
    except json.JSONDecodeError:
        if res.returncode != 0:
            raise subprocess.CalledProcessError(
                res.returncode, command, output=res.stdout, stderr=res.stderr
            )
        results = []

    if res.returncode != 0 and not results:
        raise subprocess.CalledProcessError(
            res.returncode, command, output=res.stdout, stderr=res.stderr
        )

    if not results:
        return []

    for r in results:
        for root in roots:
            if r['path'].startswith(root):
                path = r['path'].removeprefix(root).removeprefix('/')

                lines = list(range(r['start']['line'], r['end']['line'] + 1))

                cwe_ids = set()
                extra = r.get('extra', {})
                metadata = extra.get('metadata', {}) or {}
                for cwe in metadata.get('cwe', []) or []:
                    m = re.search(r'CWE-\d+', cwe)
                    if m:
                        cwe_ids.add(m[0])

                # Some rules declare CWE only in metadata.owasp / references.
                for cwe in metadata.get('references', []) or []:
                    m = re.search(r'CWE-\d+', str(cwe))
                    if m:
                        cwe_ids.add(m[0])

                item = {
                    'path': path,
                    'cwe_ids': sorted(cwe_ids),
                    'lines': lines,
                    'confidence': metadata.get('confidence'),
                    'severity': extra.get('severity'),
                    'message': extra.get('message', ''),
                    'check_id': r.get('check_id'),
                    'rules': rules,
                }
                candidates[root].append(item)
                break

    return results


# @safe(1)
# def get_candidates(src):
#     command = ['semgrep', '--config', f'{code_dir}/data/rules/{RULES}', '--json', src]
#
#     try:
#         res = subprocess.run(
#             command,
#             capture_output=True,
#             text=True,
#             check=True
#         )
#         results = json.loads(res.stdout).get('results', [])
#         if not results:
#             return []
#
#         candidates = []
#         for r in results:
#             path = r['path'].removeprefix(src).removeprefix('/')
#
#             lines = list(range(r['start']['line'], r['end']['line'] + 1))
#
#             cwe_ids = set()
#             extra = r.get('extra', {})
#             metadata = extra.get('metadata', {})
#             for cwe in metadata.get('cwe', []):
#                 m = re.search(r'CWE-\d+', cwe)
#                 if m:
#                     cwe_ids.add(m[0])
#             candidates.append({
#                 'path': path,
#                 'cwe_ids': list(cwe_ids),
#                 'lines': lines,
#                 'confidence': metadata.get('confidence'),
#                 'severity': extra.get('severity'),
#                 'message': extra.get('message')
#             })
#
#         return candidates
#
#     except subprocess.CalledProcessError as e:
#         raise Exception('CalledProcessError:', e)


@print_module
def run_all(language: str) -> None:
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/dst/{language}/rules'
    mkdir(dst_dir, True)

    examples = load_examples(src_dir)

    roots = []
    for q in tqdm(examples):
        for state in ['before', 'after']:
            root = f'{DATA_DIR}/git/src/{q["project"]}/{q[state]["commit"]}'
            if not os.path.exists(root):
                continue

            roots.append(root)

    candidates = {root: [] for root in roots}
    batch_size = 16
    for i in tqdm(range(0, len(roots), batch_size)):
        scan(roots[i: i + batch_size], candidates, RULES)

    for q in examples:
        q['results'] = []
        for state in ['before', 'after']:
            src = f'{DATA_DIR}/git/src/{q["project"]}/{q[state]["commit"]}'
            if src not in candidates:
                continue

            dst = f'{DATA_DIR}/git/dst/{q["project"]}/{q[state]["commit"]}'
            if os.path.isdir(dst):
                add_key(dst, candidates[src])

            q['results'].append({
                'state': state,
                'method': 'rules',
                'rules': RULES,
                'candidates': candidates[src]
            })

        save_example(dst_dir, q)


def get_keys(project, commit):
    src = f'{DATA_DIR}/git/dst/{project}/{commit}'

    dst = defaultdict(list)
    for key in os.listdir(src):
        with open(f'{src}/{key}/place.json') as f:
            p = json.load(f)
            dst[p['path']].append((int(key), p['start'], p['end']))

    return dst

@print_time
def run_one(rules, keys, project, commit):
    root = f'{DATA_DIR}/git/src/{project}/{commit}'
    if not os.path.exists(root):
        return []

    candidates = {root: []}
    scan([root], candidates, rules)

    candidates = candidates[root]
    if not candidates:
        return []

    for c in candidates:
        p = c['path']
        if p not in keys:
            continue
        for key, start, end in keys[p]:
            if in_place(c['lines'], start, end):
                c['key'] = key

    print(f'{rules} candidates:', len(candidates))
    return [c['key'] for c in candidates if 'key' in c]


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
