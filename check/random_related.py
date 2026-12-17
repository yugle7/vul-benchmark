import atexit
import json
import os
import random
import shutil
import sys
import tempfile
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tools.const
from tools.place import get_k

VULNERABLE = 'def f(x):\n    return eval(x)\n'
FIXED = 'def f(x):\n    return int(x)\n'
OTHER = 'def g():\n    return 1\n'


def place(name):
    return {'path': 'a.py', 'package': '', 'scopes': [], 'name': name, 'variant': 0, 'inputs': [], 'output': '',
            'start': 1, 'end': 2, 'trivial': False}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


def prepare(id, state, code):
    os.makedirs(f'{tools.const.DATA_DIR}/git/src/o/{id}/{id}-{state}')
    for name, text in [('f', code), ('g', OTHER)]:
        dst = f'{tools.const.DATA_DIR}/git/dst/o/{id}/{id}-{state}/{get_k(place(name))}'
        write(f'{dst}/snippet.txt', text)
        write(f'{dst}/context.txt', text)
        write(f'{dst}/place.json', json.dumps(place(name)))


def example(id, related=()):
    update = {'fixed': True, 'before': {**place('f'), 'snippet': VULNERABLE}, 'after': {**place('f'), 'snippet': FIXED}}
    return {'id': id, 'project': f'o/{id}', 'language': 'python', 'summary': 'eval', 'details': 'eval of user input',
            'cve_ids': [], 'cwe_ids': ['CWE-95'], 'before': {'commit': f'{id}-b'}, 'after': {'commit': f'{id}-a'},
            'related': list(related), 'updates': [update]}


class Model:
    def __init__(self, *args, **kwargs): pass
    def to(self, *args): return self
    def eval(self): pass
    @classmethod
    def from_pretrained(cls, *args, **kwargs): return cls()


def encode_batch(self, texts):
    vectors = []
    for t in texts:
        rng = np.random.default_rng(zlib.crc32(t.encode()))
        vectors.append(rng.normal(size=16))
    return np.array(vectors)


async def answer(prompts):
    return [(i, 'DECISION: VULNERABLE\nCONFIDENCE: 9\nREASON: test', {'prompt_tokens': 10, 'completion_tokens': 2})
            for i in range(len(prompts))]


def start_mock():
    tools.const.DATA_DIR = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, tools.const.DATA_DIR)

    for q in [example('q', [{'id': 'r', 'similarity': 9, 'confidence': 9}]), example('r')]:
        write(f'{tools.const.DATA_DIR}/res/python/related/{q["id"]}.json', json.dumps(q))
    prepare('q', 'a', FIXED)
    prepare('r', 'b', VULNERABLE)
    prepare('r', 'a', FIXED)

    real_exists = os.path.exists

    def exists(path):
        return path == tools.const.EMBED_DIR or real_exists(path)

    patch('transformers.AutoModel', Model).start()
    patch('transformers.AutoTokenizer', Model).start()
    patch('os.path.exists', exists).start()
    from apply import snippet as apply_snippet
    patch.stopall()

    apply_snippet.SnippetEmbedder.encode_batch = encode_batch

    from analyze import ast_pattern, fixed, snippet, str_pattern
    from apply import api_question, rules

    patch.object(fixed.client, 'get', Mock(return_value={'fixed': True, 'change_type': 'security_fix', 'confidence': 10})).start()
    patch.object(str_pattern.client, 'get', Mock(return_value=[{'pattern': r'eval\(', 'flags': [], 'confidence': 10}])).start()
    patch.object(ast_pattern.client, 'get', Mock(return_value={'pattern': r'\(METHOD SINK_COMMAND\)', 'confidence': 10})).start()
    patch.object(snippet.client, 'get', Mock(return_value=[{'vulnerable_snippet': VULNERABLE, 'confidence': 10}])).start()
    patch.object(rules, 'scan', Mock(return_value={})).start()
    patch.object(api_question, 'get', answer).start()


def run_all(language, mock=False, count=1000):
    if mock:
        start_mock()

    from analyze import main as analyze  # после mock: модули берут DATA_DIR и модель при импорте
    from apply import main as apply
    from prepare.context import upload
    from tools.utils import load_examples
    from validate import main as validate

    examples = load_examples(f'{tools.const.DATA_DIR}/res/{language}/related')
    by_id = {q['id']: q for q in examples}
    examples = [q for q in examples if q.get('related')]

    rng = random.Random(0)

    for q in rng.sample(examples, min(count, len(examples))):
        if any(state not in q for state in ['before', 'after']):
            continue

        related = [r for r in q['related'] if r.get('id') in by_id and not r.get('error')]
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


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="python"
    )

    args.add_argument(
        "--mock",
        action="store_true"
    )

    args = args.parse_args()
    run_all(args.language, args.mock)
