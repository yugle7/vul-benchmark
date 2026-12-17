import csv
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyze import main as analyze
from apply import api_question, ast_pattern, rules, snippet, str_pattern
from prepare.context import upload
from tools.const import DATA_DIR, CODE_DIR, USAGE
from tools.utils import load_examples, load_snippets
from validate import main as validate

METHODS = ['ast_patterns', 'str_patterns', 'snippets', 'rules/tbank', 'rules/community']
COLUMNS = ['functions'] + METHODS + ['preliminary_candidates', 'candidates', 'time', 'prompt_tokens', 'completion_tokens']
MIN_CONFIDENCE = 0.5

analyzed = set()


def load(language):
    return {q['id']: q for q in load_examples(f'{DATA_DIR}/res/{language}/related')}


def get_patterns(r):
    for state in ['before', 'after']:
        upload(r['project'], r[state]['commit'], r['language'])

    analyze.run_one(r)
    validate.run_one(r)


def save(path, rows):
    with open(path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_one(row, examples):
    if float(row['confidence']) < MIN_CONFIDENCE:
        return

    start = time.time()
    USAGE.clear()

    r = examples[row['example_id']]
    q = examples[row['id']]
    project = q['project']
    commit = q[row['state']]['commit']
    print(f'{r["id"]} -> {q["id"]}')

    if r['id'] not in analyzed:
        get_patterns(r)
        analyzed.add(r['id'])

    upload(project, commit, q['language'])
    snippets = load_snippets(project, commit)
    row['functions'] = len(snippets)

    found = {
        'ast_patterns': ast_pattern.run_one(r, snippets),
        'str_patterns': str_pattern.run_one(r, snippets),
        'snippets': snippet.run_one(r, snippets),
        'rules/tbank': rules.run_one(r, project, commit, 'tbank'),
        'rules/community': rules.run_one(r, project, commit, 'community'),
    }

    keys = set()
    for method in METHODS:
        row[method] = len(set(found[method]))
        keys.update(found[method])
    row['preliminary_candidates'] = len(keys)

    preliminary_snippets = {key: snippets[key] for key in keys}
    candidates = api_question.run_one(r, preliminary_snippets)
    row['candidates'] = len(candidates)

    row['time'] = round(time.time() - start, 1)
    row['prompt_tokens'] = USAGE['prompt_tokens']
    row['completion_tokens'] = USAGE['completion_tokens']


def run_all(language):
    src = f'{CODE_DIR}/data/{language}/src.csv'
    dst = f'{CODE_DIR}/data/{language}/dst.csv'

    with open(src) as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        for column in COLUMNS:
            row.setdefault(column, '')

    examples = load(language)
    for row in rows:
        if not row['functions']:
            run_one(row, examples)
            save(dst, rows)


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
