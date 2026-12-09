import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.ast import get_S
from validate import ast_pattern, str_pattern

BEFORE = 'x = 1\nrun(cmd)\n'
AFTER = 'x = 1\nlog(cmd)\n'
BROKEN = '(unclosed'

# A real update (Jinjava isRestrictedClass) and what the LLM generated for it.
JAVA_BEFORE = """public class JinjavaBeanELResolver {

  protected boolean isRestrictedClass(Object o) {
    if (o == null) {
      return false;
    }

    return (
      (o.getClass().getPackage() != null &&
        o.getClass().getPackage().getName().startsWith("java.lang.reflect")) ||
      o instanceof Class ||
      o instanceof ClassLoader ||
      o instanceof Thread ||
      o instanceof Method ||
      o instanceof Field ||
      o instanceof Constructor ||
      o instanceof JinjavaInterpreter
    );
  }

}"""
JAVA_AFTER = JAVA_BEFORE.replace(
    '(o.getClass().getPackage() != null &&\n        o.getClass().getPackage().getName().startsWith("java.lang.reflect")) ||',
    '(oPackage != null &&\n        (oPackage.getName().startsWith(JAVA_LANG_REFLECT_PACKAGE) ||\n'
    '          oPackage.getName().startsWith(JACKSON_DATABIND_PACKAGE))) ||',
)
# The first misses the very code it was made from; the second matches it but spells out half of the method,
# including a project class.
LLM_MISS = (
    r'return\s*\(\s*\(\s*(?:[^)]*\.)?getPackage\(\s*\)\s*!=\s*null\s*&&\s*(?:[^)]*\.)?getName\(\s*\)\s*\.startsWith'
    r'\s*\(\s*"java\.lang\.reflect"\s*\)\s*\)\s*\|\|\s*(?:[^|]*instanceof\s+Class\s*)+\s*\|\|\s*'
    r'(?:[^|]*instanceof\s+ClassLoader\s*)+\s*\|\|\s*(?:[^|]*instanceof\s+Thread\s*)+\s*\|\|\s*'
    r'(?:[^|]*instanceof\s+Method\s*)+\s*\|\|\s*(?:[^|]*instanceof\s+Field\s*)+\s*\|\|\s*'
    r'(?:[^|]*instanceof\s+Constructor\s*)+\s*\|\|\s*(?:[^|]*instanceof\s+JinjavaInterpreter\s*)+\s*\)'
)
LLM_COPY = (
    r'startsWith\s*\(\s*"java\.lang\.reflect"\s*\).*?instanceof\s+Class.*?instanceof\s+ClassLoader.*?'
    r'instanceof\s+Thread.*?instanceof\s+Method.*?instanceof\s+Field.*?instanceof\s+Constructor.*?'
    r'instanceof\s+JinjavaInterpreter'
)
GOOD = r'getName\(\)\s*\.startsWith\s*\(\s*"java\.lang\.reflect"\s*\)'  # the construct only
GENERAL = r'instanceof\s+ClassLoader'  # also in the fixed code


def pat(p, *flags):
    return p if isinstance(p, dict) else {'pattern': p, 'flags': list(flags), 'confidence': 9}


def example(language, key, patterns, before=BEFORE, after=AFTER, updates=1):
    update = {'fixed': True, 'before': {'snippet': before}, 'after': {'snippet': after}}
    return {'project': 'o/r', 'language': language, 'after': {'commit': 'c'}, 'updates': [update] * updates,
            key: [pat(p) for p in patterns]}


def run(module, ex, project_snippets=('log(a)',) * 5):
    with patch.object(module, 'read_snippets', return_value=list(project_snippets)), patch('builtins.print'):
        module.run_one(ex)
    return ex


def errors(ex, key):
    return [p.get('error') for p in ex[key]]


class StrPatternTest(unittest.TestCase):
    def java(self, patterns, **kwargs):
        ex = example('java', 'str_patterns', patterns, JAVA_BEFORE, JAVA_AFTER, **kwargs)
        return errors(run(str_pattern, ex, ['int f() { return 1; }'] * 5), 'str_patterns')

    def test_a_single_fixed_update_is_checked_too(self):
        # misses its own code, overfitted copy, matches the fix, the construct only
        patterns = [LLM_MISS, pat(LLM_COPY, 'DOTALL', 'MULTILINE'), GENERAL, GOOD]
        self.assertEqual(['before', 'copy', 'after', None], self.java(patterns))
        self.assertEqual(['before', 'copy', 'after', None], self.java(patterns, updates=2))

    def test_a_short_pattern_is_never_a_copy(self):
        self.assertEqual([None], errors(run(str_pattern, example('java', 'str_patterns', [r'run\(\w+\)'])), 'str_patterns'))

    def test_a_long_pattern_on_a_large_function_is_not_a_copy(self):
        sinks = r'(?:run|' + '|'.join(f'operation{i}' for i in range(20)) + r')\('
        self.assertGreater(len(sinks), 200)
        big = 'x = 1\n' * 500
        ex = example('java', 'str_patterns', [sinks], before=big + 'run(cmd)\n', after=big + 'log(cmd)\n')
        self.assertEqual([None], errors(run(str_pattern, ex), 'str_patterns'))

    def test_a_broken_pattern_does_not_stop_the_others_from_being_checked(self):
        # fail, misses its own code, matches the fix, fine
        ex = run(str_pattern, example('java', 'str_patterns', [BROKEN, 'zzz', 'x = 1', r'run\(']))
        self.assertEqual(['fail', 'before', 'after', None], errors(ex, 'str_patterns'))

    def test_a_slow_pattern_does_not_stop_the_others_from_being_checked(self):
        slow = 'a' * 40 + '!'
        ex = run(str_pattern, example('java', 'str_patterns', [r'(a|aa)+$', 'zzz'], before=slow, after='b'))
        self.assertEqual(['timeout', 'before'], errors(ex, 'str_patterns'))

    def test_a_pattern_that_times_out_on_the_project_does_not_stop_the_common_check(self):
        # fine on its own code, but hangs on the first function of the project
        slow_on_project = r'run|(a|aa)+$'
        project = ['a' * 40 + '!'] + ['run(a)'] * 20
        ex = run(str_pattern, example('java', 'str_patterns', [slow_on_project, 'run']), project_snippets=project)
        self.assertEqual(['timeout', 'common'], errors(ex, 'str_patterns'))


class AstPatternTest(unittest.TestCase):
    VULNERABLE = 'def f(x):\n    return eval(x)\n'
    FIXED = 'def f(x):\n    return int(x)\n'

    def python(self, patterns):
        ex = example('python', 'ast_patterns', patterns, self.VULNERABLE, self.FIXED)
        return errors(run(ast_pattern, ex, ['def g(): pass'] * 5), 'ast_patterns')

    def test_a_broken_pattern_does_not_stop_the_others_from_being_checked(self):
        patterns = [BROKEN, r'\(no_such_node', r'\(METHOD SINK_COMMAND\)']
        self.assertEqual(['fail', 'before', None], self.python(patterns))

    def test_the_whole_tree_as_a_pattern_is_a_copy(self):
        tree = re.escape(get_S('python')(self.VULNERABLE))
        self.assertEqual(['copy', None], self.python([tree, r'\(METHOD SINK_COMMAND\)']))


if __name__ == '__main__':
    unittest.main()
