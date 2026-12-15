import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.const import DATA_DIR
from tools.utils import load_examples, is_test_path
from upload.version import to_version, is_release


def get_flags(q):
    s = q['states'][0]
    diff = {c['filename'] for c in s.get('changes', []) if not is_test_path(c['filename'])}
    linked = {c['filename'] for r in q.get('references', []) for c in r.get('changes', [])} & diff
    fixed = {u['after']['path'] for u in q.get('updates', []) if u.get('fixed')}
    return {
        'vulnerable release is a pre-release': not is_release(to_version(s['tag']['vulnerable'])),
        'patched release is still vulnerable': bool(s['tag'].get('still_vulnerable')),
        'more than 16 changed files': len(diff) > 16,
        'no linked commit in the release diff': not linked,
        'no fix found': not fixed,
        'fix in a linked file': bool(fixed & linked),
        'fix only outside the linked files': bool(fixed and linked and not fixed & linked),
    }


def run_all(language):
    examples = load_examples(f'{DATA_DIR}/res/{language}/fixed')
    ids = defaultdict(list)
    for q in examples:
        for flag, on in get_flags(q).items():
            if on:
                ids[flag].append(q['id'])

    print(len(examples), 'examples')
    for flag, xs in ids.items():
        print(f'{len(xs):5}  {flag}: {", ".join(xs[:3])}')


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="python"
    )

    args = args.parse_args()
    run_all(args.language)
