from tqdm import tqdm

from apply.ast_pattern import get_pattern
from tools.const import print_module, DATA_DIR
from tools.java_ast import get_s_expression
from tools.utils import load_examples, save_example, read_snippets, get_snippets


def before(q: dict) -> dict:
    patterns = [p for p in q['ast_patterns'] if not p.get('error')]
    if not patterns:
        return

    snippets = get_snippets(q, 'before')
    snippets = [get_s_expression(s) for s in snippets]

    for q in patterns:
        n = 0
        try:
            pattern = get_pattern(q)
            for s in snippets:
                if pattern.search(s, timeout=1):
                    n += 1

        except TimeoutError as e:
            print(e)
            q['error'] = 'timeout'
            break
        except Exception as e:
            print(e)
            q['error'] = 'fail'
            break

        if n == 0:
            q['error'] = 'before'


def after(q: dict):
    patterns = [p for p in q['ast_patterns'] if not p.get('error')]
    if not patterns:
        return

    snippets = get_snippets(q, 'after')
    snippets = [get_s_expression(s) for s in snippets]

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
            break
        except Exception as e:
            print(e)
            q['error'] = 'fail'
            break


def validate(q: dict) -> dict:
    patterns = [p for p in q['ast_patterns'] if not p.get('error')]
    if not patterns:
        return

    commit = q['after']['commit']
    project = q['project']

    snippets = read_snippets(project, commit)
    snippets = [get_s_expression(s) for s in snippets]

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
            break
        except Exception as e:
            print(e)
            q['error'] = 'fail'
            break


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


def run_one(example):
    if not example['ast_patterns']:
        return example

    for pattern in example['ast_patterns']:
        pattern.pop('error', None)

    before(example)
    after(example)
    validate(example)

    return example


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
