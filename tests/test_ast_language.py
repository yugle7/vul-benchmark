import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apply import ast_pattern as apply_ast
from tools.const import CWES
from validate import ast_pattern as validate_ast

# language -> (vulnerable code, fixed code, pattern matching only the vulnerable AST, pattern matching both)
CASES = {
    'python': (
        'def f(x):\n    return eval(x)\n',
        'def f(x):\n    return int(x)\n',
        r'\(function_definition.*?\(METHOD SINK_COMMAND\)',
        r'\(function_definition',
    ),
    'java': (
        'class A { String f(String x) { return Runtime.getRuntime().exec(x); } }',
        'class A { String f(String x) { return x.trim(); } }',
        r'\(method_declaration.*?\(METHOD SINK_COMMAND\)',
        r'\(method_declaration',
    ),
}


def example(language, patterns):
    vulnerable, fixed, _, _ = CASES[language]
    return {
        'language': language,
        'ast_patterns': [{'pattern': p, 'confidence': 9} for p in patterns],
        'updates': [{'fixed': True, 'before': {'snippet': vulnerable}, 'after': {'snippet': fixed}}],
    }


class ValidateTest(unittest.TestCase):
    def test_patterns_are_checked_against_the_asts_of_their_own_language(self):
        for language, (_, _, specific, both) in CASES.items():
            with self.subTest(language):
                q = example(language, [specific, both, r'\(no_such_node'])

                validate_ast.before(q)
                validate_ast.after(q)

                errors = [p.get('error') for p in q['ast_patterns']]
                # specific: matches the vulnerable code only; both: also matches the fix; the last: matches nothing
                self.assertEqual([None, 'after', 'before'], errors)


class ApplyTest(unittest.TestCase):
    def test_candidates_are_found_in_python_code(self):
        vulnerable, fixed, specific, _ = CASES['python']
        cwe = next(iter(CWES))

        target = {'id': 'T', 'project': 'o/r', 'cwe_ids': [cwe],
                  'related': [{'id': 'R', 'similarity': 9, 'confidence': 9}],
                  'before': {'commit': 'b'}, 'after': {'commit': 'a'}}
        related = {'id': 'R', 'cwe_ids': [cwe], 'related': [], 'ast_patterns': [{'pattern': specific, 'confidence': 9}]}
        code = {'b': {1: vulnerable, 2: fixed}, 'a': {3: fixed}}

        with tempfile.TemporaryDirectory() as data, patch('builtins.print'):
            for folder, examples in (('related', (target, related)), ('ast_patterns', (related,))):
                src = Path(data, 'res', 'python', folder)
                src.mkdir(parents=True)
                for q in examples:
                    (src / f"{q['id']}.json").write_text(json.dumps(q))

            with patch.object(apply_ast, 'DATA_DIR', data), \
                    patch.object(apply_ast, 'load_snippets', side_effect=lambda project, commit: code[commit]):
                apply_ast.run_all('python')

            rows = Path(data, 'res', 'python', 'ast_patterns', 'results.csv').read_text().split()

        self.assertEqual(['R,T,o/r,b,before,1,9'], rows)  # only the vulnerable function

if __name__ == '__main__':
    unittest.main()
