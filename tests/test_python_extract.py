import os
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cityhash import CityHash64

from tools.place import get_k
from tools.python_extract import Extractor

SOURCE = '''\
import sys

if sys.version_info >= (3, 8):
    def compat(x):
        return x + 1
else:
    def compat(x):
        return x - 1


def use():
    return compat(1)


def outer(flag):
    if flag:
        def inner(v):
            return v + 1
    else:
        def inner(v):
            return v - 1
    return inner(1)


@singledispatch
def render(arg):
    return str(arg)


@render.register
def _(arg: int):
    return "int"


@render.register
def _(arg: str):
    return "str"


class A:
    def run(self, x):
        return x


class B:
    def run(self, x):
        return x * 2


def unique():
    return A().run(1)
'''


class SameNameFunctionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with open(os.path.join(cls.tmp.name, 'm.py'), 'w', encoding='utf-8') as f:
            f.write(SOURCE)

        cls.e = Extractor()
        cls.e.find_calls(cls.tmp.name, ['m.py'])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def methods(self, name):
        return [m for m in self.e.methods if m.name == name]

    def test_identities_are_unique(self):
        for attr in ('psni', 'k'):
            counts = Counter(getattr(m, attr) for m in self.e.methods)
            self.assertEqual([], [v for v, n in counts.items() if n > 1], attr)

    def test_variants_are_numbered_in_source_order(self):
        for name in ('compat', 'inner', '_'):
            ms = self.methods(name)
            self.assertEqual(2, len(ms), name)
            self.assertEqual([0, 1], [m.variant for m in ms], name)
            self.assertLess(ms[0].start, ms[1].start)

    def test_first_definition_keeps_legacy_key(self):
        # Keys of functions that were never ambiguous must not change, so
        # previously prepared data stays addressable.
        for m in self.e.methods:
            if m.variant:
                continue
            name = '.'.join(m.scopes + [m.name])
            legacy = CityHash64(f'{m.path}:{name}({",".join(m.inputs)})->{m.output}')
            self.assertEqual(legacy, m.k, m.psni)

    def test_get_k_roundtrip(self):
        for m in self.e.methods:
            self.assertEqual(m.k, get_k(m.to_json()), m.psni)

    def test_get_k_accepts_records_without_variant(self):
        # place.json files written before `variant` existed.
        for m in self.e.methods:
            if m.variant:
                continue
            q = m.to_json()
            del q['variant']
            self.assertEqual(m.k, get_k(q), m.psni)

    def test_call_reaches_every_variant(self):
        use = self.methods('use')[0]
        compat = {m.psni for m in self.methods('compat')}
        self.assertEqual(compat, set(self.e.callees[use.psni]))

        outer = self.methods('outer')[0]
        inner = {m.psni for m in self.methods('inner')}
        self.assertEqual(inner, set(self.e.callees[outer.psni]))

    def test_context_of_a_variant_excludes_its_sibling(self):
        first, second = self.methods('compat')
        self.assertIn('x + 1', self.e.get_context(first))
        self.assertNotIn('x - 1', self.e.get_context(first))
        self.assertIn('x - 1', self.e.get_context(second))
        self.assertNotIn('x + 1', self.e.get_context(second))

        int_, str_ = self.methods('_')
        self.assertIn('"int"', self.e.get_context(int_))
        self.assertNotIn('"str"', self.e.get_context(int_))
        self.assertIn('"str"', self.e.get_context(str_))
        self.assertNotIn('"int"', self.e.get_context(str_))

    def test_snippet_does_not_leak_variant_marker(self):
        for m in self.methods('inner'):
            snippet = self.e.get_snippet(m)
            self.assertNotIn('#', snippet)
            self.assertTrue(snippet.startswith('def outer(flag):'), snippet)

    def test_same_name_in_different_scopes_is_still_resolved(self):
        a, b = self.methods('run')
        self.assertEqual(0, a.variant)
        self.assertEqual(0, b.variant)
        self.assertNotEqual(a.psni, b.psni)

        unique = self.methods('unique')[0]
        self.assertEqual([a.psni], self.e.callees[unique.psni])


if __name__ == '__main__':
    unittest.main()
