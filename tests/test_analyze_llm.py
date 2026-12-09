import inspect
import json
import os
import random
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyze import fixed, related
from prompt import ast_pattern as ast_prompt, fixed as fixed_prompt, related as related_prompt
from prompt import snippet as snippet_prompt, str_pattern as str_prompt
from prompt.client import LLMError
from prompt.utils import clear
from tools.parallel import pmap
from tools.utils import is_test_path, is_test_update, load_examples, save_example

_tag = iter(range(1_000_000))


def side(path, n):
    return {'path': path, 'snippet': f'{n}', 'context': f'{n}'}


def update(before_path='src/main/java/A.java', after_path=None, **extra):
    n = next(_tag)  # every update has its own code, so tests can tell them apart
    return {'before': side(before_path, f'old-{n}'), 'after': side(after_path or before_path, f'new-{n}'), **extra}


def example(id, cwes, updates):
    return {'id': id, 'cwe_ids': cwes, 'cve_ids': [], 'language': 'java', 'project': 'o/r',
            'details': id, 'summary': id, 'updates': updates}


VERDICT = {'same_function': True, 'has_vulnerability': True, 'fixes_vulnerability': True,
           'change_type': 'security_fix', 'confidence': 9, 'reasoning': 'r'}


class IsTestPathTest(unittest.TestCase):
    def test_test_code(self):
        for path in ['src/test/java/org/x/ATest.java', 'xstream/src/test/com/x/SecurityVulnerabilityTest.java',
                     'tests/unit/test_core.py', 'pkg/tests/helpers.py', 'pkg/test/helpers.py', 'Test/Foo.java',
                     'pkg/test_core.py', 'pkg/core_test.py', 'conftest.py', 'pkg/conftest.py']:
            with self.subTest(path):
                self.assertTrue(is_test_path(path))

    def test_production_code_with_test_in_its_name(self):
        for path in [
            'src/main/java/hudson/tasks/test/TestResult.java',  # a real package named `test` (junit-plugin)
            'src/main/java/hudson/plugins/testng/TestNGProjectAction.java',
            'src/main/java/com/cavisson/jenkins/BuildActionStopTest.java',
            'src/main/test/Foo.java', 'src/main/java/Foo.java', 'pkg/core.py', 'pkg/contest.py',
            'pkg/latest.py', 'pkg/attestation.py', 'src/testing/X.java', 'README.md', '',
        ]:
            with self.subTest(path):
                self.assertFalse(is_test_path(path))

    def test_update_is_test_only_when_both_sides_are(self):
        test, prod = {'path': 'src/test/A.java'}, {'path': 'src/main/A.java'}
        self.assertTrue(is_test_update(test, test))
        self.assertFalse(is_test_update(test, prod))
        self.assertFalse(is_test_update(prod, test))
        self.assertFalse(is_test_update({}, {}))


class PromptTest(unittest.TestCase):
    """The prompt is the cache key: it must be a pure function of its inputs."""

    def setUp(self):
        self.q = example('q', ['CWE-79'], [update(fixed=True)])
        self.r = example('r', ['CWE-79'], [update(fixed=True)])

    def prompts(self):
        q, r = self.q, self.r
        u = q['updates'][0]
        return {
            'fixed': fixed_prompt.get_prompt(q, u['before'], u['after']),
            'related': related_prompt.get_prompt(q, r),
            'str_pattern': str_prompt.get_prompt(q, u['before'], u['after']),
            'ast_pattern': ast_prompt.get_prompt(q, u['before'], u['after'], lambda code: f'AST({code})'),
            'snippet': snippet_prompt.get_prompt(q, u['before'], u['after']),
        }

    def test_no_prompt_embeds_a_memory_address_or_function_repr(self):
        for name, prompt in self.prompts().items():
            with self.subTest(name):
                self.assertNotIn('<function', prompt)
                self.assertNotRegex(prompt, r' at 0x[0-9a-f]+')

    def test_snippet_prompt_contains_its_instructions(self):
        # It used to interpolate the INSTRUCTIONS function itself.
        prompt = self.prompts()['snippet']

        self.assertIn(snippet_prompt.INSTRUCTIONS('java').strip(), prompt)
        self.assertIn('Generate 2-5 new pairs', prompt)

    def test_prompts_are_stable_between_calls(self):
        self.assertEqual(self.prompts(), self.prompts())

    def test_static_instructions_come_first_so_calls_share_a_prefix(self):
        # Providers cache by common prefix: the per-example text must come after the instructions.
        other = example('other', ['CWE-89'], [update(fixed=True)])
        other['details'] = 'something else entirely'
        u, v = self.q['updates'][0], other['updates'][0]
        modules = {
            'fixed': (fixed_prompt, lambda q, u: fixed_prompt.get_prompt(q, u['before'], u['after'])),
            'str_pattern': (str_prompt, lambda q, u: str_prompt.get_prompt(q, u['before'], u['after'])),
            'ast_pattern': (ast_prompt, lambda q, u: ast_prompt.get_prompt(q, u['before'], u['after'], str)),
            'snippet': (snippet_prompt, lambda q, u: snippet_prompt.get_prompt(q, u['before'], u['after'])),
        }
        for name, (module, build) in modules.items():
            with self.subTest(name):
                instructions = module.INSTRUCTIONS('java') if callable(module.INSTRUCTIONS) else module.INSTRUCTIONS
                shared = os.path.commonprefix([build(self.q, u), build(other, v)])
                self.assertIn(instructions.strip(), shared)

    def test_every_field_the_parsers_read_is_requested_in_the_schema(self):
        for module in (fixed_prompt, related_prompt, str_prompt, ast_prompt, snippet_prompt):
            for key in re.findall(r"res\.get\('(\w+)'", inspect.getsource(module)):
                with self.subTest(module=module.__name__, key=key):
                    self.assertIn(f'"{key}"', module.SCHEMA)

    def test_schemas_do_not_show_a_literal_confidence_to_anchor_on(self):
        for module in (fixed_prompt, related_prompt, str_prompt, ast_prompt, snippet_prompt):
            with self.subTest(module.__name__):
                self.assertNotRegex(module.SCHEMA, r'"confidence":\s*\d')

    def test_ast_prompt_is_not_java_only(self):
        for language, node in (('java', 'method_declaration'), ('python', 'function_definition')):
            with self.subTest(language):
                self.assertIn(node, ast_prompt.INSTRUCTIONS(language))
        prompt = ast_prompt.get_prompt(self.q, self.q['updates'][0]['before'], self.q['updates'][0]['after'], str)
        self.assertEqual(0, prompt.count('```') % 2)  # fences are balanced


class ClearTest(unittest.TestCase):
    def test_boilerplate_sections_are_dropped_and_the_rest_is_kept(self):
        text = ('### Summary\nXSS in the viewer.\n\n### Impact\nAttackers run scripts.\n\n'
                '### Resources\nTo exploit this, start a mock server.\n\n'
                '### References\nhttps://example.com/a\nhttps://example.com/b\n\n'
                '### For more information\nEmail us at security@example.com\n')

        out = clear(text)

        self.assertIn('XSS in the viewer.', out)
        self.assertIn('Attackers run scripts.', out)
        self.assertIn('start a mock server', out)  # `Resources` can hold the exploitation steps
        for gone in ('example.com', 'References', 'For more information', 'security@'):
            self.assertNotIn(gone, out)

    def test_markdown_links_keep_their_text_but_code_is_untouched(self):
        self.assertEqual('see the docs and x', clear('see [the docs](https://a.b/c_(d)) and [x](http://y)'))
        self.assertEqual('handlers[0](event)', clear('handlers[0](event)'))

    def test_headings_lose_their_markers(self):
        self.assertEqual('Details\ntext', clear('### Details\ntext'))


class PmapTest(unittest.TestCase):
    def test_keeps_input_order_whatever_the_completion_order(self):
        def slow_first(x):
            time.sleep(0.05 if x < 3 else 0)
            return x * x

        self.assertEqual([x * x for x in range(20)], pmap(slow_first, range(20), workers=8))

    def test_runs_concurrently_up_to_the_worker_limit(self):
        running, peak, lock = [], [0], threading.Lock()

        def work(_):
            with lock:
                running.append(1)
                peak[0] = max(peak[0], len(running))
            time.sleep(0.05)
            with lock:
                running.pop()

        pmap(work, range(16), workers=4)
        self.assertTrue(1 < peak[0] <= 4, peak)

    def test_llm_workers_env(self):
        peak, running, lock = [0], [], threading.Lock()

        def work(_):
            with lock:
                running.append(1)
                peak[0] = max(peak[0], len(running))
            time.sleep(0.01)
            with lock:
                running.pop()

        with patch.dict(os.environ, {'LLM_WORKERS': '1'}):
            pmap(work, range(6))
        self.assertEqual(1, peak[0])

        with patch.dict(os.environ, {'LLM_WORKERS': 'many'}):  # garbage falls back to the default
            self.assertEqual(['1', '2'], pmap(str, [1, 2]))

    def test_a_failing_worker_cancels_the_rest_and_raises(self):
        started = []

        def work(x):
            started.append(x)
            if x == 1:
                raise ValueError('boom')
            time.sleep(0.02)

        with self.assertRaisesRegex(ValueError, 'boom'):
            pmap(work, range(500), workers=2)

        self.assertLess(len(started), 500)

    def test_empty_input(self):
        self.assertEqual([], pmap(str, []))


class FixedStageTest(unittest.TestCase):
    def judge(self, q, before, after, raw=VERDICT):
        with patch.object(fixed.client.client, 'get', return_value=raw) as llm:
            return fixed.client.get(q, before, after), llm

    def test_test_only_updates_are_not_sent_to_the_llm(self):
        u = update('src/test/java/ATest.java')

        res, llm = self.judge(example('q', [], [u]), u['before'], u['after'])

        llm.assert_not_called()
        self.assertEqual({'fixed': False, 'change_type': 'test', 'skipped': 'test_path'}, res)

    def test_update_moving_between_test_and_production_is_still_judged(self):
        u = update('src/test/A.java', 'src/main/A.java')

        res, llm = self.judge(example('q', [], [u]), u['before'], u['after'])

        self.assertEqual(1, llm.call_count)
        self.assertTrue(res['fixed'])

    def test_skipping_can_be_turned_off(self):
        u = update('src/test/java/ATest.java')

        with patch.object(fixed_prompt, 'SKIP_TEST_UPDATES', False):
            res, llm = self.judge(example('q', [], [u]), u['before'], u['after'])

        self.assertEqual(1, llm.call_count)

    def test_failed_call_is_an_error_not_a_verdict(self):
        u = update()
        with patch.object(fixed.client.client, 'get', side_effect=LLMError('gave up')):
            res = fixed.client.get(example('q', [], [u]), u['before'], u['after'])

        self.assertEqual({'error': 'gave up'}, res)

    def test_run_all_saves_only_examples_with_code_and_keeps_verdicts_in_place(self):
        ups = [update(f'src/main/java/F{i}.java') for i in range(30)]
        for u in ups:
            u['before']['snippet'] = f"<<{u['before']['path']}>>"
        with_code = example('GHSA-1', ['CWE-1'], ups + [update('src/test/java/FTest.java')])
        without = example('GHSA-2', ['CWE-1'], [update('src/main/B.java')])
        without['updates'][0]['before']['snippet'] = ''

        def fake(prompt):  # the verdict says which file it was asked about
            time.sleep(random.Random(prompt).random() * 0.01)
            return {**VERDICT, 'reasoning': re.search(r'<<(.*?)>>', prompt)[1]}

        with tempfile.TemporaryDirectory() as data, patch('builtins.print'), \
                patch.object(fixed, 'DATA_DIR', data), patch.dict(os.environ, {'LLM_WORKERS': '8'}):
            src = Path(data, 'res', 'java', 'context,snippet')
            src.mkdir(parents=True)
            for q in (with_code, without):
                (src / f"{q['id']}.json").write_text(json.dumps(q))

            with patch.object(fixed.client.client, 'get', side_effect=fake):
                fixed.run_all('java')

            out = Path(data, 'res', 'java', 'fixed')
            self.assertEqual(['GHSA-1.json'], sorted(os.listdir(out)))
            saved = json.loads((out / 'GHSA-1.json').read_text())['updates']

        self.assertEqual([u['before']['path'] for u in ups], [u['reasoning'] for u in saved[:30]])
        self.assertEqual('test_path', saved[30]['skipped'])


def reference(examples, get):
    """The original nested loop of analyze.related.run_all, verbatim."""
    for q in examples:
        q['related'] = []

    i = 0
    for q in examples:
        i += 1
        cwe_ids = set(q['cwe_ids'])

        for r in examples[i:]:
            if not cwe_ids.intersection(r['cwe_ids']):
                continue

            res = get(q, r)
            if res and isinstance(res, dict):
                res['id'] = r['id']
                q['related'].append(res.copy())
                res['id'] = q['id']
                r['related'].append(res)

        q['related'].sort(key=lambda d: (d['similarity'], d['confidence']), reverse=True)


class RelatedStageTest(unittest.TestCase):
    @staticmethod
    def fake_get(q, r):
        # Deterministic in the pair, with ties (stable sort), failed pairs and a random completion order.
        a, b = sorted((q['id'], r['id']))
        rng = random.Random(f'{a}{b}')
        time.sleep(rng.random() * 0.003)
        if rng.random() < 0.15:
            return {}
        return {'similarity': rng.randint(5, 8), 'confidence': rng.randint(8, 9), 'reasoning': f'{a}/{b}',
                'prompt': 'v1', 'model': 'm'}

    def test_output_is_identical_to_the_original_sequential_loop(self):
        rng = random.Random(7)
        pool = ['CWE-79', 'CWE-89', 'CWE-22', 'CWE-502']

        with tempfile.TemporaryDirectory() as data, patch('builtins.print'):
            src = Path(data, 'res', 'java', 'fixed')
            src.mkdir(parents=True)
            for i in range(25):
                q = example(f'GHSA-{i:03}', rng.sample(pool, rng.randint(1, 2)), [])
                (src / f"{q['id']}.json").write_text(json.dumps(q))

            expected = Path(data, 'expected')
            expected.mkdir()
            examples = load_examples(str(src))
            reference(examples, self.fake_get)
            for q in examples:
                save_example(str(expected), q)

            for workers in ('1', '3', '16'):
                with self.subTest(workers=workers), patch.dict(os.environ, {'LLM_WORKERS': workers}), \
                        patch.object(related, 'DATA_DIR', data), \
                        patch.object(related.client, 'get', side_effect=self.fake_get):
                    related.run_all('java')

                    out = Path(data, 'res', 'java', 'related')
                    self.assertEqual(sorted(os.listdir(expected)), sorted(os.listdir(out)))
                    for name in os.listdir(expected):  # byte for byte, key order included
                        self.assertEqual((expected / name).read_bytes(), (out / name).read_bytes(), name)

            self.assertTrue(any(q['related'] for q in examples))


if __name__ == '__main__':
    unittest.main()
