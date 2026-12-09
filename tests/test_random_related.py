import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_one
from tools.const import DATA_DIR
from tools.utils import load_examples

from analyze import main as analyze
from validate import main as validate

if __name__ == '__main__':
    language = 'python'
    count = 10

    src_dir = f'{DATA_DIR}/res/{language}/related'

    examples = load_examples(src_dir)
    by_id = {q['id']: q for q in examples}
    examples = [q for q in examples if q.get('related')]

    rng = random.Random(0)

    for q in rng.sample(examples, min(count, len(examples))):
        related = [
            r for r in q['related']
            if r.get('id') in by_id and not r.get('error')
        ]
        if not related:
            continue

        r = by_id[rng.choice(related)['id']]
        project = r['project']
        cwe = ', '.join(q.get('cwe_ids') or [])

        analyze.run_one(q)
        validate.run_one(q)
        for state in ['before', 'after']:
            commit = r[state]['commit']
            src = f'{DATA_DIR}/git/src/{project}/{commit}'
            dst = f'{DATA_DIR}/git/dst/{project}/{commit}'

            if not os.path.isdir(src) or not os.path.isdir(dst):
                continue

            print('state:', state)
            print(f'{q["id"]} -> {r["id"]}')
            print('project:', project)
            print('commit:', commit)
            print('cwe:', cwe)

            candidates = run_one.find_candidates(q, project, commit)
            print('candidates:', len(candidates))
