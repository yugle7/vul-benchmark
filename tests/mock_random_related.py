"""Runs tests/test_random_related.py offline: fake data in a temp DATA_DIR, fake /embed model, fake LLM and scanner.

    python tests/mock_random_related.py
"""
import atexit
import json
import os
import runpy
import shutil
import sys
import tempfile
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.const
tools.const.DATA_DIR = DATA = tempfile.mkdtemp()  # before any module copies it from tools.const
atexit.register(shutil.rmtree, DATA)

from tools.place import get_k

VULNERABLE, FIXED, OTHER = 'def f(x):\n    return eval(x)\n', 'def f(x):\n    return int(x)\n', 'def g():\n    return 1\n'


def place(name):
    return {'path': 'a.py', 'package': '', 'scopes': [], 'name': name, 'variant': 0, 'inputs': [], 'output': '',
            'start': 1, 'end': 2, 'trivial': False}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


def prepare(id, state, code):
    """The project `o/id` at a commit, as prepare leaves it: its functions in git/dst."""
    os.makedirs(f'{DATA}/git/src/o/{id}/{id}-{state}')
    for name, text in [('f', code), ('g', OTHER)]:
        for file, content in [('snippet', text), ('context', text), ('place', json.dumps(place(name)))]:
            write(f'{DATA}/git/dst/o/{id}/{id}-{state}/{get_k(place(name))}/{file}.{"json" if file == "place" else "txt"}', content)


def example(id, related=()):
    update = {'fixed': True, 'before': {**place('f'), 'snippet': VULNERABLE}, 'after': {**place('f'), 'snippet': FIXED}}
    return {'id': id, 'project': f'o/{id}', 'language': 'python', 'summary': 'eval', 'details': 'eval of user input',
            'cve_ids': [], 'cwe_ids': ['CWE-95'], 'before': {'commit': f'{id}-b'}, 'after': {'commit': f'{id}-a'},
            'related': list(related), 'updates': [update]}


for q in [example('q', [{'id': 'r', 'similarity': 9, 'confidence': 9}]), example('r')]:
    write(f'{DATA}/res/python/related/{q["id"]}.json', json.dumps(q))
prepare('q', 'a', FIXED)
prepare('r', 'b', VULNERABLE)
prepare('r', 'a', FIXED)


class Model:  # stands in for the /embed model and its tokenizer
    def __init__(self, *args, **kwargs): pass
    def to(self, *args): return self
    def eval(self): pass
    @classmethod
    def from_pretrained(cls, *args, **kwargs): return cls()


exists = lambda path, real=os.path.exists: path == '/embed' or real(path)
with patch('transformers.AutoModel', Model), patch('transformers.AutoTokenizer', Model), patch('os.path.exists', exists):
    from apply import snippet as apply_snippet  # builds its `embedder` from the fakes
apply_snippet.SnippetEmbedder.encode_batch = lambda self, texts: np.array(  # equal code, equal vector
    [np.random.default_rng(zlib.crc32(t.encode())).normal(size=16) for t in texts])

from analyze import ast_pattern, fixed, snippet, str_pattern
from apply import api_question, rules


async def answer(prompts):
    return [(i, 'DECISION: VULNERABLE\nCONFIDENCE: 9\nREASON: test', {'prompt_tokens': 10, 'completion_tokens': 2})
            for i in range(len(prompts))]


with patch.object(fixed.client, 'get', Mock(return_value={'fixed': True, 'change_type': 'security_fix', 'confidence': 10, 'reasoning': 'x'})), \
        patch.object(str_pattern.client, 'get', Mock(return_value=[{'pattern': r'eval\(', 'flags': [], 'confidence': 10}])), \
        patch.object(ast_pattern.client, 'get', Mock(return_value={'pattern': r'\(METHOD SINK_COMMAND\)', 'confidence': 10})), \
        patch.object(snippet.client, 'get', Mock(return_value=[{'vulnerable_snippet': VULNERABLE, 'confidence': 10}])), \
        patch.object(rules, 'scan'), patch.object(api_question, 'get', answer):
    runpy.run_path(str(ROOT / 'tests/test_random_related.py'), run_name='__main__')
