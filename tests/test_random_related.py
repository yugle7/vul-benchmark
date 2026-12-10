import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from prepare.context import upload
from tools.const import DATA_DIR
from tools.utils import load_examples

from analyze import main as analyze
from apply import main as apply
from validate import main as validate

if __name__ == '__main__':
    language = 'python'
    count = 1000

    src_dir = f'{DATA_DIR}/res/{language}/related'

    examples = load_examples(src_dir)
    by_id = {q['id']: q for q in examples}
    examples = [q for q in examples if q.get('related')]

    rng = random.Random(0)

    for q in rng.sample(examples, min(count, len(examples))):
        if any(state not in q for state in ['before', 'after']):
            continue

        related = [
            r for r in q['related']
            if r.get('id') in by_id and not r.get('error')
        ]
        if not related:
            continue

        for state in ['before', 'after']:
            upload(q['project'], q[state]['commit'], q['language'])

        r = by_id[rng.choice(related)['id']]
        project = r['project']
        cwe = ', '.join(q.get('cwe_ids') or [])

        analyze.run_one(q)
        validate.run_one(q)

        for state in ['before', 'after']:
            commit = r[state]['commit']

            print('state:', state)
            print(f'{q["id"]} -> {r["id"]}')
            print('project:', project)
            print('commit:', commit)
            print('cwe:', cwe)

            upload(project, commit, q['language'])
            candidates = apply.run_one(q, project, commit)
            print('candidates:', len(candidates))
