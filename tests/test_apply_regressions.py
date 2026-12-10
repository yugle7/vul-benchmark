import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apply import api_question, ast_pattern, rules, str_pattern

# 'a' * 60 + '!' makes this regex backtrack until the 1 s regex timeout; 'eval(' is a genuine match.
SLOW = {'pattern': r'(a|aa)+$|eval\(', 'flags': [], 'confidence': 9}
SLOW_TEXT = 'a' * 60 + '!'


class RulesLinesTest(unittest.TestCase):
    """semgrep lines are 1-based, place.json rows are 0-based (def f at rows 2-4 is lines 3-5)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch.object(rules, 'DATA_DIR', self.tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

        os.makedirs(f'{self.tmp.name}/git/src/o/p/c')
        for key, start, end in [(1, 2, 4), (2, 6, 7), (3, 9, 9)]:
            folder = f'{self.tmp.name}/git/dst/o/p/c/{key}'
            os.makedirs(folder)
            with open(f'{folder}/place.json', 'w') as f:
                json.dump({'path': 'a.py', 'start': start, 'end': end}, f)

    def scan(self, lines):
        def fake_scan(roots, candidates, rule, timeout=300):
            candidates[roots[0]].append({'path': 'a.py', 'lines': lines})

        keys = rules.get_keys('o/p', 'c')
        with patch.object(rules, 'scan', fake_scan):
            return rules.run_one('tbank', keys, 'o/p', 'c')

    def test_a_finding_on_the_last_line_belongs_to_the_function(self):
        self.assertEqual([1], self.scan([5]))

    def test_a_finding_on_the_first_line_belongs_to_the_function(self):
        self.assertEqual([1], self.scan([3]))

    def test_a_finding_on_the_line_before_the_function_does_not(self):
        self.assertEqual([], self.scan([2]))  # the blank/previous line, not part of function 1
        self.assertEqual([], self.scan([6]))  # the line before function 2 (rows 6-7 = lines 7-8)

    def test_a_one_line_function(self):
        self.assertEqual([3], self.scan([10]))

    def test_add_key_uses_the_same_mapping(self):
        candidates = [{'path': 'a.py', 'lines': [5]}, {'path': 'a.py', 'lines': [2]}]
        rules.add_key(f'{self.tmp.name}/git/dst/o/p/c', candidates)
        self.assertEqual([1, None], [c.get('key') for c in candidates])


class GetCandidatesTimeoutTest(unittest.TestCase):
    def check(self, module):
        # The function that times out must not hide the others, wherever it is in the order.
        for snippets in (
                {1: SLOW_TEXT, 2: 'x = eval(y)', 3: 'z = eval(w)'},
                {2: 'x = eval(y)', 3: 'z = eval(w)', 1: SLOW_TEXT},
        ):
            with self.subTest(order=list(snippets)):
                found = [c['key'] for c in module.get_candidates(snippets, [SLOW])]
                self.assertEqual([2, 3], sorted(found))

    def test_str_pattern(self):
        self.check(str_pattern)

    def test_ast_pattern(self):
        self.check(ast_pattern)

    def test_a_broken_pattern_does_not_stop_the_others(self):
        bad = {'pattern': '(', 'flags': [], 'confidence': 10}
        good = {'pattern': r'eval\(', 'flags': [], 'confidence': 1}
        for module in (str_pattern, ast_pattern):
            with self.subTest(module=module.__name__):
                found = [c['key'] for c in module.get_candidates({1: 'eval(x)'}, [bad, good])]
                self.assertEqual([1], found)


class ApiQuestionConfigTest(unittest.TestCase):
    example = {'cve_ids': [], 'cwe_ids': [], 'details': '', 'summary': '', 'language': 'python'}

    def test_no_api_url_is_an_error_not_an_empty_answer(self):
        with patch.object(api_question, 'API_URL', ''):
            with self.assertRaises(api_question.ConfigError):
                asyncio.run(api_question.get(['prompt']))
            with self.assertRaises(api_question.ConfigError):
                api_question.run_one(self.example, {1: 'def f(): pass'})

    def test_nothing_to_ask_needs_no_api_url(self):
        with patch.object(api_question, 'API_URL', ''):
            self.assertEqual([], asyncio.run(api_question.get([])))
            self.assertEqual([], api_question.run_one(self.example, {}))

    def test_api_url_with_a_path_is_accepted(self):
        async def answer(session, prompt, i, semaphore, max_retries=5):
            return i, 'DECISION: VULNERABLE\nCONFIDENCE: 9\nREASON: ok', {}

        for url in ('http://127.0.0.1:9/v1', 'http://127.0.0.1:9/v1/'):
            with self.subTest(url=url), patch.object(api_question, 'API_URL', url), \
                    patch.object(api_question, 'send_request', answer):
                result = asyncio.run(api_question.get(['prompt']))
                self.assertEqual([(0, 'DECISION: VULNERABLE\nCONFIDENCE: 9\nREASON: ok', {})], result)


if __name__ == '__main__':
    unittest.main()
