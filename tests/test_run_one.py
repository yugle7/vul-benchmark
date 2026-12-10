import io
import json
import os
import unittest
from contextlib import redirect_stdout
from contextlib import ExitStack, contextmanager
from unittest.mock import Mock, patch

import main
import run_one
from analyze import ast_pattern, fixed, snippet, str_pattern
from apply import question as apply_question
from apply import rules as apply_rules
from tools.utils import load_snippets


class FindCandidatesTest(unittest.TestCase):
    def setUp(self):
        self.example = {'language': 'java'}
        self.apply_run_one = Mock(return_value=['candidate'])

    @contextmanager
    def patches(self, exists):
        with ExitStack() as stack:
            stack.enter_context(patch.object(run_one.apply, 'run_one', self.apply_run_one))
            stack.enter_context(patch.object(run_one, 'DATA_DIR', '/data'))
            stack.enter_context(patch.object(run_one.os.path, 'exists', side_effect=exists))
            clone = stack.enter_context(patch.object(run_one, 'clone'))
            checkout = stack.enter_context(patch.object(run_one, 'checkout'))
            copy_files = stack.enter_context(patch.object(run_one, 'copy_files'))
            rmdir = stack.enter_context(patch.object(run_one, 'rmdir'))
            walk = stack.enter_context(patch.object(run_one, 'walk'))
            yield clone, checkout, copy_files, rmdir, walk

    def test_existing_project_and_functions(self):
        with self.patches([True, True]) as (clone, checkout, copy_files, rmdir, walk):
            result = run_one.find_candidates(self.example, 'owner/repo', 'abc')

        self.assertEqual(result, ['candidate'])
        clone.assert_not_called()
        checkout.assert_not_called()
        copy_files.assert_not_called()
        rmdir.assert_not_called()
        walk.assert_not_called()
        self.apply_run_one.assert_called_once_with(self.example, 'owner/repo', 'abc')

    def test_downloads_and_extracts_missing_project(self):
        with self.patches([False, False]) as (clone, checkout, copy_files, rmdir, walk):
            result = run_one.find_candidates(self.example, 'owner/repo', 'abc')

        tmp = '/data/tmp/owner/repo/abc'
        src = '/data/git/src/owner/repo/abc'
        dst = '/data/git/dst/owner/repo/abc'

        self.assertEqual(result, ['candidate'])
        clone.assert_called_once_with('owner/repo', tmp)
        checkout.assert_called_once_with(tmp, 'abc')
        copy_files.assert_called_once_with(tmp, src, 'java')
        rmdir.assert_called_once_with(tmp)
        walk.assert_called_once_with(src, dst, 'java')
        self.apply_run_one.assert_called_once_with(self.example, 'owner/repo', 'abc')

    def test_downloads_without_extraction(self):
        with self.patches([False, True]) as (clone, checkout, copy_files, rmdir, walk):
            result = run_one.find_candidates(self.example, 'owner/repo', 'abc')

        tmp = '/data/tmp/owner/repo/abc'
        src = '/data/git/src/owner/repo/abc'

        self.assertEqual(result, ['candidate'])
        clone.assert_called_once_with('owner/repo', tmp)
        checkout.assert_called_once_with(tmp, 'abc')
        copy_files.assert_called_once_with(tmp, src, 'java')
        rmdir.assert_called_once_with(tmp)
        walk.assert_not_called()
        self.apply_run_one.assert_called_once_with(self.example, 'owner/repo', 'abc')

    def test_extracts_functions_for_existing_project(self):
        with self.patches([True, False]) as (clone, checkout, copy_files, rmdir, walk):
            result = run_one.find_candidates(self.example, 'owner/repo', 'abc')

        src = '/data/git/src/owner/repo/abc'
        dst = '/data/git/dst/owner/repo/abc'

        self.assertEqual(result, ['candidate'])
        clone.assert_not_called()
        checkout.assert_not_called()
        copy_files.assert_not_called()
        rmdir.assert_not_called()
        walk.assert_called_once_with(src, dst, 'java')
        self.apply_run_one.assert_called_once_with(self.example, 'owner/repo', 'abc')


class MainScenarioTest(unittest.TestCase):
    def test_main_and_find_candidates_with_mocked_llm(self):
        example = {
            'id': 'GHSA-2chv-87wj-pjv2',
            'project': 'OHDSI/WebAPI',
            'language': 'java',
            'details': 'SQL injection in FeatureExtractionService.java',
            'summary': 'SQL injection',
            'cve_ids': ['CVE-2019-15563'],
            'cwe_ids': ['CWE-89'],
            'updates': [
                {
                    'before': {'snippet': 'Runtime.getRuntime().exec(cmd);'},
                    'after': {'snippet': 'System.out.println(cmd);'},
                    'fixed': True,
                }
            ],
        }

        llm_fixed = Mock(return_value={
            'fixed': True,
            'change_type': 'security_fix',
            'confidence': 10,
            'reasoning': 'exec is removed',
        })
        llm_str = Mock(return_value=[{'pattern': 'exec', 'confidence': 10, 'flags': []}])
        llm_ast = Mock(return_value={'pattern': '.*', 'confidence': 10})
        llm_snippet = Mock(return_value=[{'vulnerable_snippet': 'Runtime.getRuntime().exec(cmd);', 'confidence': 10}])

        with patch.object(main.upload, 'run_one'), \
             patch.object(main.prepare, 'run_one'), \
             patch.object(main.validate, 'run_one'), \
             patch.object(fixed.client, 'get', llm_fixed), \
             patch.object(str_pattern.client, 'get', llm_str), \
             patch.object(ast_pattern.client, 'get', llm_ast), \
             patch.object(snippet.client, 'get', llm_snippet):
            prepared = main.run_one(example)

        self.assertIs(prepared, example)
        self.assertEqual(example['str_patterns'], [{'pattern': 'exec', 'confidence': 10, 'flags': []}])
        self.assertEqual(example['ast_patterns'], [{'pattern': '.*', 'confidence': 10}])
        self.assertEqual(len(example['snippets']), 1)
        llm_fixed.assert_called_once()
        llm_str.assert_called_once()
        llm_ast.assert_called_once()
        llm_snippet.assert_called_once()

        found = Mock(return_value=['candidate'])
        with patch.object(run_one, 'clone'), \
             patch.object(run_one, 'checkout'), \
             patch.object(run_one, 'copy_files'), \
             patch.object(run_one, 'rmdir'), \
             patch.object(run_one, 'walk'), \
             patch.object(run_one.apply, 'run_one', found):
            result = run_one.find_candidates(example, 'owner/repo', 'abc')

        self.assertEqual(result, ['candidate'])
        found.assert_called_once_with(example, 'owner/repo', 'abc')


class RealProjectTest(unittest.TestCase):
    project = 'jenkinsci/semantic-versioning-plugin'
    commit = '647ed2e32acf543c2865c654a0287c73efea0bf3'

    @classmethod
    def setUpClass(cls):
        src = f'{run_one.DATA_DIR}/git/src/{cls.project}/{cls.commit}'
        if not os.path.isdir(src):
            raise unittest.SkipTest(f'project is not extracted: {src}')

        cls.snippets = load_snippets(cls.project, cls.commit)
        if not cls.snippets:
            raise unittest.SkipTest('project functions are not extracted')

        key = next(iter(cls.snippets))
        with open(f'{run_one.DATA_DIR}/git/dst/{cls.project}/{cls.commit}/{key}/place.json', encoding='utf-8') as file:
            cls.place = json.load(file)

    def test_apply_run_one(self):
        def fake_scan(roots, candidates, rules, timeout=300):
            for root in roots:
                candidates[root].append({
                    'path': self.place['path'],
                    'lines': [self.place['start'] + 1],  # semgrep lines are 1-based, place rows 0-based
                    'confidence': 'HIGH',
                })

        async def fake_get(prompts):
            return [
                (i, 'DECISION: VULNERABLE\nCONFIDENCE: 9\nREASON: test', {
                    'prompt_tokens': 10,
                    'completion_tokens': 2,
                })
                for i in range(len(prompts))
            ]

        example = {
            'id': 'GHSA-test',
            'project': 'OHDSI/WebAPI',
            'language': 'java',
            'details': 'SQL injection',
            'summary': 'SQL injection',
            'cve_ids': [],
            'cwe_ids': [],
            'str_patterns': [{'pattern': r'public\s+class\s+\w+', 'flags': [], 'confidence': 10}],
            'ast_patterns': [{'pattern': '.*', 'confidence': 10}],
            'snippets': [{'vulnerable_snippet': 'public class Example {}'}],
        }

        with patch.object(apply_rules, 'scan', side_effect=fake_scan) as scan, \
             patch.object(apply_question, 'get', side_effect=fake_get) as llm:
            output = io.StringIO()
            with redirect_stdout(output):
                results = run_one.find_candidates(example, self.project, self.commit)

        text = output.getvalue()

        self.assertTrue(results)
        self.assertTrue(all(candidate['key'] in self.snippets for candidate in results))
        self.assertEqual(scan.call_count, 2)
        self.assertEqual(llm.call_count, 1)

        self.assertIn('apply.ast_pattern.run_one:', text)
        self.assertIn('apply.str_pattern.run_one:', text)
        self.assertIn('apply.snippet.run_one:', text)
        self.assertEqual(text.count('apply.rules.run_one:'), 2)
        self.assertIn("'prompt_tokens':", text)
        self.assertIn("'completion_tokens':", text)


if __name__ == '__main__':
    unittest.main()
