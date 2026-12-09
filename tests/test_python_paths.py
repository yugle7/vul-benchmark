import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.utils import get_python_paths


def make_tree(root: str, files: list[str]) -> None:
    for f in files:
        path = os.path.join(root, f)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('')


class PythonPathsTest(unittest.TestCase):
    def paths(self, files: list[str]) -> dict[str, list[str]]:
        with tempfile.TemporaryDirectory() as tmp:
            make_tree(tmp, files)
            with contextlib.redirect_stdout(io.StringIO()):
                return {k: sorted(v) for k, v in get_python_paths(tmp).items()}

    def test_flat_layout_package_is_extracted(self):
        # The package lives next to pyproject.toml, outside src/ and tests/.
        roots = self.paths([
            'pyproject.toml',
            'setup.py',
            'pkg/__init__.py',
            'pkg/core.py',
            'pkg/sub/deep/util.py',
            'tests/test_core.py',
        ])

        self.assertEqual(
            ['pkg/__init__.py', 'pkg/core.py', 'pkg/sub/deep/util.py', 'setup.py'],
            roots[''],
        )
        self.assertEqual(['tests/test_core.py'], roots['tests'])

    def test_every_file_goes_to_exactly_one_root(self):
        files = [
            'setup.py',
            'pkg/a.py',
            'pkg/b/c.py',
            'src/lib/d.py',
            'tests/unit/e.py',
            'examples/f.py',
            'docs/conf.py',
        ]
        roots = self.paths(files)

        assigned = [p for paths in roots.values() for p in paths]
        self.assertEqual(sorted(files), sorted(assigned))

    def test_most_specific_root_wins(self):
        roots = self.paths([
            'setup.py',
            'pkg/a.py',
            'src/lib/b.py',
            'tests/unit/c.py',
            'services/api/pyproject.toml',
            'services/api/app/d.py',
        ])

        self.assertEqual(['pkg/a.py', 'setup.py'], roots[''])
        self.assertEqual(['src/lib/b.py'], roots['src'])
        self.assertEqual(['tests/unit/c.py'], roots['tests'])
        # A nested project (own build file) is its own root, not part of ''.
        self.assertEqual(['services/api/app/d.py'], roots['services/api'])

    def test_src_layout_is_unchanged(self):
        roots = self.paths(['pyproject.toml', 'src/pkg/__init__.py', 'src/pkg/a.py'])

        self.assertEqual({'src': ['src/pkg/__init__.py', 'src/pkg/a.py']}, roots)

    def test_ignored_directories_are_skipped(self):
        roots = self.paths([
            'pkg/a.py',
            'venv/lib/x.py',
            '.tox/y.py',
            'build/z.py',
            'pkg/__pycache__/w.py',
        ])

        self.assertEqual({'': ['pkg/a.py']}, roots)

    def test_only_python_files(self):
        roots = self.paths(['pkg/a.py', 'pkg/b.java', 'pkg/c.txt'])

        self.assertEqual({'': ['pkg/a.py']}, roots)


if __name__ == '__main__':
    unittest.main()
