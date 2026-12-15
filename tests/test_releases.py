import unittest
from collections import defaultdict
from unittest.mock import patch

from prepare import reachable
from prepare.updates import get_changed_paths
from upload import advisory
from upload.version import to_version, is_release

TAGS = {t: f'sha-{t}' for t in ['v1.26.0', 'v1.27.0rc2', 'v1.27.0', 'v1.27.1', 'providers-ssh/1.26.9']}
ADVISORY = {'ghsa_id': 'GHSA-a', 'cwes': [{'cwe_id': 'CWE-22'}], 'vulnerabilities': [
    {'package': {'name': 'synapse'}, 'vulnerable_version_range': '< 1.27.0', 'first_patched_version': '1.27.0'}]}
COMPARE = {'status': 'ahead', 'base_commit': {'commit': {'committer': {'date': '2021-01-01'}}}}


def fix_states(others=(), in_vulnerable=False):
    with patch.object(advisory, 'github_get', return_value=COMPARE), \
            patch.object(advisory, 'load_state', lambda p, c: {'commit': c, 'date': '2021-02-01'}), \
            patch.object(advisory, 'is_ahead', return_value=in_vulnerable):
        return advisory.get_fix_states(ADVISORY, 'o/synapse', TAGS, ['fix'], defaultdict(list, {'synapse': list(others)}))


class ReleasesTest(unittest.TestCase):
    def test_versions(self):
        tags = ['1.0.dev1', '1.0a1', '1.0b2', '1.0rc1', '1.0', '1.0.post1']
        self.assertEqual(tags, sorted(tags, key=to_version))
        self.assertEqual([False] * 4 + [True] * 2, [is_release(to_version(t)) for t in tags])

    def test_package_tags(self):
        self.assertEqual(['providers-ssh/1.26.9'], list(advisory.get_package_tags(TAGS, 'apache-airflow-providers-ssh')))
        self.assertNotIn('providers-ssh/1.26.9', advisory.get_package_tags(TAGS, 'synapse'))

    def test_releases_not_pre_releases(self):
        s, = fix_states()
        self.assertEqual(('v1.26.0', 'v1.27.0', 'sha-v1.26.0'), (s['tag']['vulnerable'], s['tag']['patched'], s['ancestor']['commit']))

    def test_patched_release_moves_past_another_advisory(self):
        s, = fix_states([('GHSA-b', {'CWE-22'}, '< 1.27.1'), ('GHSA-c', {'CWE-79'}, '< 2.0')])
        self.assertEqual(('v1.27.1', []), (s['tag']['patched'], s['tag']['still_vulnerable']))

    def test_vulnerable_release_with_every_linked_commit(self):
        self.assertEqual([], fix_states(in_vulnerable=True))

    def test_one_range(self):
        states = [{'commit': 'a', 'date': '2', 'ancestor': {'commit': 'a0'}}, {'commit': 'b', 'date': '1', 'ancestor': {'commit': 'b0'}}]
        with patch.object(reachable, 'is_reachable', lambda p, c, b: c == 'b'):
            q = reachable.run_one({'project': 'o/p', 'branch': 'main', 'states': states})
        self.assertEqual(('b0', 'b', 1), (q['before']['commit'], q['after']['commit'], len(q['states'])))

    def test_changed_paths(self):
        changes = [{'filename': f, 'status': 'added'} for f in ['tests/test_a.py', 'big.py', 'hint.py']]
        self.assertEqual(['hint.py'], get_changed_paths([{'changes': changes}], lambda p: p == 'hint.py', n=1))


if __name__ == '__main__':
    unittest.main()
