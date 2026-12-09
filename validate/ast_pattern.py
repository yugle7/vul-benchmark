from tqdm import tqdm

from apply.ast_pattern import get_pattern
from tools.const import print_module, DATA_DIR
from tools.ast import get_S
from tools.utils import load_examples, save_example, read_snippets, get_snippets


PATTERN_SHARE = 3
PATTERN_FLOOR = 150

def before(q: dict) -> dict:
    patterns = [p for p in q['ast_patterns'] if not p.get('error')]
    if not patterns:
        return

    snippets = get_snippets(q, 'before')
    S = get_S(q['language'])
    snippets = [S(s) for s in snippets]

    for q in patterns:
        n = 0
        try:
            p = get_pattern(q)
            for s in snippets:
                if p.search(s, timeout=1):
                    n += 1

        except TimeoutError as e:
            print(e)
            q['error'] = 'timeout'
            continue
        except Exception as e:
            print(e)
            q['error'] = 'fail'
            continue

        if n == 0:
            q['error'] = 'before'
        elif len(p.pattern) > max(PATTERN_FLOOR, max(map(len, snippets)) // PATTERN_SHARE):
            q['error'] = 'copy'


def after(q: dict):
    patterns = [p for p in q['ast_patterns'] if not p.get('error')]
    if not patterns:
        return

    snippets = get_snippets(q, 'after')
    S = get_S(q['language'])
    snippets = [S(s) for s in snippets]

    for q in q['ast_patterns']:
        try:
            pattern = get_pattern(q)
            for s in snippets:
                if pattern.search(s, timeout=1):
                    q['error'] = 'after'
                    break

        except TimeoutError as e:
            q['error'] = 'timeout'
            print(e)
            continue
        except Exception as e:
            print(e)
            q['error'] = 'fail'
            continue


def validate(q: dict) -> dict:
    patterns = [p for p in q['ast_patterns'] if not p.get('error')]
    if not patterns:
        return

    commit = q['after']['commit']
    project = q['project']

    snippets = read_snippets(project, commit)
    S = get_S(q['language'])
    snippets = [S(s) for s in snippets]

    for q in patterns:
        try:
            pattern = get_pattern(q)
            n = min(10, max(5, len(snippets) // 2000))
            for s in snippets:
                if pattern.search(s, timeout=1):
                    n -= 1
                    if n == 0:
                        q['error'] = 'common'
                        break

        except TimeoutError as e:
            print(e)
            q['error'] = 'timeout'
            continue
        except Exception as e:
            print(e)
            q['error'] = 'fail'
            continue


@print_module
def run_all(language):
    dst_dir = f'{DATA_DIR}/res/{language}/ast_patterns'
    examples = load_examples(dst_dir)

    for q in tqdm(examples):
        if not q['ast_patterns']:
            continue
        for p in q['ast_patterns']:
            if p.get('error'):
                p.pop('error')

        before(q)
        after(q)
        validate(q)

        save_example(dst_dir, q)


def run_one(example, force=True):
    if example['ast_patterns']:
        if force:
            for p in example['ast_patterns']:
                p.pop('error', None)

        before(example)
        after(example)
        validate(example)


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
    run_all(args.language)
