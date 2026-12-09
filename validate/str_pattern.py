from tqdm import tqdm

from apply.str_pattern import get_pattern
from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, save_example, read_snippets, get_snippets

PATTERN_SHARE = 3
PATTERN_FLOOR = 150


def before(q: dict) -> dict:
    snippets = get_snippets(q, 'before')
    if not snippets:
        return

    for q in q['str_patterns']:
        if 'error' in q:
            continue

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
    snippets = get_snippets(q, 'after')
    if not snippets:
        return

    for q in q['str_patterns']:
        if 'error' in q:
            continue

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
    patterns = [p for p in q['str_patterns'] if not p.get('error')]
    if not patterns:
        return

    commit = q['after']['commit']
    project = q['project']

    snippets = read_snippets(project, commit)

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
    dst_dir = f'{DATA_DIR}/res/{language}/str_patterns'
    examples = load_examples(dst_dir)

    for q in tqdm(examples):
        if not q['str_patterns']:
            continue

        before(q)
        after(q)
        validate(q)

        save_example(dst_dir, q)


def run_one(example, force=True):
    if example['str_patterns']:
        if force:
            for p in example['str_patterns']:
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
