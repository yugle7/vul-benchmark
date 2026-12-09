from tqdm import tqdm

from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, save_example, get_snippets, read_snippets, state_exists
from apply.snippet import embedder

MAX_SNIPPETS_COUNT = 1000


def counts(q: dict, snippets: list[str]):
    embeddings = embedder.get([s['vulnerable_snippet'] for s in q['snippets']])
    return (embeddings @ embedder.get(snippets).T > embedder.similarity).sum(axis=1)


def before(q: dict):
    snippets = get_snippets(q, 'before')
    if len(snippets) < 10:
        return

    for s, n in zip(q['snippets'], counts(q, snippets)):
        if n == 0:
            s['error'] = 'before'


def after(q: dict):
    snippets = get_snippets(q, 'after')
    if not snippets:
        return

    for s, n in zip(q['snippets'], counts(q, snippets)):
        if n:
            s['error'] = 'after'


def validate(q: dict, snippets: list[str]):
    for s, n in zip(q['snippets'], counts(q, snippets)):
        if n > max(4, len(snippets) // 100):
            s['error'] = 'common'


@print_module
def run_all(language):
    dst_dir = f'{DATA_DIR}/res/{language}/snippets'
    examples = load_examples(dst_dir)

    for q in tqdm(examples):
        if not q['snippets']:
            continue

        project = q['project']
        commit = q['after']['commit']

        if not state_exists(project, commit):
            continue

        before(q)
        after(q)

        if all(s.get('error') for s in q['snippets']):
            print(project)
            continue

        snippets = read_snippets(project, commit)[:MAX_SNIPPETS_COUNT]
        validate(q, snippets)

        save_example(dst_dir, q)


def run_one(example):
    if not example['snippets']:
        return

    project = example['project']
    commit = example['after']['commit']
    if not state_exists(project, commit):
        return

    before(example)
    after(example)

    if all(snippet.get('error') for snippet in example['snippets']):
        return

    snippets = read_snippets(project, commit)[:MAX_SNIPPETS_COUNT]
    validate(example, snippets)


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
