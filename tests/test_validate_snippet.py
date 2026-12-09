import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from validate import snippet
from validate.snippet import Client, before


class FakeEmbedder:
    """Unit vectors by keyword: 'exec', 'log', 'other' and any unknown text are unrelated to each other,
    'both' is 0.7 similar to 'exec' and to 'log'."""
    VECTORS = {'exec': [1, 0, 0, 0], 'log': [0, 1, 0, 0], 'other': [0, 0, 1, 0], 'both': [0.7, 0.7, 0, np.sqrt(0.02)]}

    def __init__(self, similarity=0.6):
        self.similarity = similarity

    def get(self, texts):
        return np.array([next((v for k, v in self.VECTORS.items() if k in t), [0, 0, 0, 1]) for t in texts], dtype=float)


def update(before='exec(cmd)', after='log(cmd)'):
    return {'fixed': True, 'before': {'snippet': before}, 'after': {'snippet': after}}


def example(*generated, updates=10, before='exec(cmd)', after='log(cmd)'):
    return {'project': 'o/r', 'after': {'commit': 'c'}, 'updates': [update(before, after)] * updates,
            'snippets': [{'vulnerable_snippet': g} for g in generated]}


def errors(q):
    return [s.get('error') for s in q['snippets']]


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.client = Client(FakeEmbedder())

    def test_before_rejects_a_snippet_unlike_the_code_it_was_made_from(self):
        q = example('exec(x)', 'unrelated')
        before(q)
        self.assertEqual([None, 'before'], errors(q))

    def test_after_rejects_a_snippet_like_the_fixed_code(self):
        q = example('exec(x)', 'log(x)', before='exec(cmd)', after='log(cmd)')
        after(q)
        self.assertEqual([None, 'after'], errors(q))

    def test_validate_rejects_a_snippet_similar_to_too_many_project_functions(self):
        q = example('exec(x)', 'log(x)')
        validate(q, ['exec(a)'] * 5 + ['other'] * 295)  # at most max(4, 300 // 100) may be similar
        self.assertEqual(['common', None], errors(q))

        q = example('exec(x)')
        validate(q, ['exec(a)'] * 4 + ['other'] * 296)
        self.assertEqual([None], errors(q))

    def test_the_threshold_is_the_embedders(self):
        # 'both' is 0.7 similar to 'exec': similar for apply's threshold, not for a stricter one, and strictly above
        for similarity, expected in ((0.6, [None]), (0.7, ['before']), (0.8, ['before'])):
            q = example('both', before='exec(cmd)')
            before(q)
            self.assertEqual(expected, errors(q), similarity)

    def test_the_embedder_is_applys_unless_given(self):
        applys = types.SimpleNamespace(embedder=FakeEmbedder())
        q = example('exec(x)', 'unrelated')
        with patch.dict(sys.modules, {'apply.snippet': applys}):
            before(q)
        self.assertEqual([None, 'before'], errors(q))

    def test_run_one_uses_all_three_checks(self):
        q = example('exec(x)', 'log(x)', 'unrelated')  # fine, matches the fix, unlike its own code
        with patch.object(snippet, 'client', self.client), patch.object(snippet, 'state_exists', return_value=True), \
                patch.object(snippet, 'read_snippets', return_value=['other'] * 300):
            snippet.run_one(q)
        self.assertEqual([None, 'after', 'before'], errors(q))

        q = example('exec(x)')  # common in the project
        with patch.object(snippet, 'client', self.client), patch.object(snippet, 'state_exists', return_value=True), \
                patch.object(snippet, 'read_snippets', return_value=['exec(a)'] * 10):
            snippet.run_one(q)
        self.assertEqual(['common'], errors(q))


if __name__ == '__main__':
    unittest.main()
