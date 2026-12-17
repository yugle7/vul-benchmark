import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apply import api_question, ast_pattern, rules, snippet, str_pattern
from prepare.context import upload
from tools.const import DATA_DIR
from tools.utils import load_examples, load_snippets

METHODS = ['ast_patterns', 'str_patterns', 'snippets', 'rules/tbank', 'rules/community']
COLUMNS = ['functions'] + METHODS + ['preliminary_candidates', 'candidates']
MIN_CONFIDENCE = 0.5


def load(language):
    examples = {q['id']: q for q in load_examples(f'{DATA_DIR}/res/{language}/related')}

    for method in METHODS:
        for q in load_examples(f'{DATA_DIR}/res/{language}/{method}'):
            examples[q['id']][method] = q[method]

    return examples


def save(path, rows):
    with open(path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_one(row, examples):
    if float(row['confidence']) < MIN_CONFIDENCE:
        return

    r = examples[row['r_id']]
    q = examples[row['q_id']]
    project = q['project']
    commit = q[row['state']]['commit']
    print(f'{r["id"]} -> {q["id"]}')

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


def run_all(path, language):
    with open(path) as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        for column in COLUMNS:
            row.setdefault(column, '')

    examples = load(language)
    for row in rows:
        if not row['functions']:
            run_one(row, examples)
            save(path, rows)


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument("path")

    args.add_argument(
        "--language",
        type=str,
        default="python"
    )

    args = args.parse_args()
    run_all(args.path, args.language)
