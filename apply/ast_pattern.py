import regex as re

from tqdm import tqdm

from tools.ast import get_S
from tools.const import is_selected, print_module, DATA_DIR, print_time
from tools.utils import load_examples, save_example, load_snippets, get_related, mkdir


def get_pattern(q):
    pattern = q['pattern'].replace('\\\\', '\\')
    return re.compile(rf'{pattern}')


def get_candidates(snippets: dict, patterns: list[dict]) -> list[dict]:
    for q in sorted(patterns, key=lambda d: -d['confidence']):
        try:
            pattern = get_pattern(q)
        except Exception as e:
            print(e)
            continue

        for key, s in snippets.items():
            try:
                found = pattern.search(s, timeout=1)
            except Exception as e:  # a timeout on one function must not drop the rest
                print(e)
                continue

            if found:
                yield {
                    'pattern': q['pattern'],
                    'confidence': q['confidence'],
                    'key': key,
                }


@print_module
def run_all(language):
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/dst/{language}/ast_pattern'
    mkdir(dst_dir, True)

    examples = load_examples(src_dir)
    S = get_S(language)

    src = {q['id']: q for q in examples}
    for q in tqdm(examples):
        related = [r for r in get_related(q) if r['id'] in src]
        if not related:
            continue

        for state in ['before', 'after']:
            snippets = load_snippets(q['project'], q[state]['commit'])
            snippets = {k: S(v) for k, v in snippets.items()}

            for r in related:
                dst = src[r['id']]
                if not is_selected(dst):
                    continue

                patterns = [p for p in dst['ast_patterns'] if not p.get('error')]
                if not patterns:
                    continue

                candidates = list(get_candidates(snippets, patterns))
                q['results'].append({
                    'id': r['id'],
                    'state': state,
                    'method': 'ast_pattern',
                    'candidates': candidates
                })

        save_example(dst_dir, q)


@print_time
def run_one(example, snippets):
    if not snippets:
        return []
    patterns = [p for p in example['ast_patterns'] if not p.get('error')]
    if not patterns:
        return []

    S = get_S(example['language'])

    snippets = {k: S(v) for k, v in snippets.items()}
    candidates = list(get_candidates(snippets, patterns))

    print('ast_pattern candidates:', len(candidates))
    return [c['key'] for c in candidates]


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
