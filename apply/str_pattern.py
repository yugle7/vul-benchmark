from tqdm import tqdm

import regex as re
from tools.const import is_selected, print_module, MAX_CANDIDATES_COUNT, DATA_DIR, print_time
from tools.utils import load_examples, save_example, load_snippets, get_related, mkdir

FLAGS = {
    'ASCII': re.ASCII,
    'A': re.ASCII,
    'IGNORECASE': re.IGNORECASE,
    'I': re.IGNORECASE,
    'MULTILINE': re.MULTILINE,
    'M': re.MULTILINE,
    'DOTALL': re.DOTALL,
    'S': re.DOTALL,
    'UNICODE': re.UNICODE,
    'U': re.UNICODE,
    'VERBOSE': re.VERBOSE,
    'X': re.VERBOSE,
    'LOCALE': re.LOCALE,
    'L': re.LOCALE
}


def get_pattern(q):
    flags = 0
    for f in q['flags']:
        flags |= FLAGS.get(f.upper(), 0)
    pattern = q['pattern'].replace('\\\\', '\\')
    return re.compile(rf'{pattern}', flags)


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
    dst_dir = f'{DATA_DIR}/dst/{language}/str_pattern'
    mkdir(dst_dir, True)

    examples = load_examples(src_dir)
    src = {q['id']: q for q in examples}

    for q in tqdm(examples):
        related = [r for r in get_related(q) if r['id'] in src]
        if not related:
            continue

        for state in ['before', 'after']:
            snippets = load_snippets(q['project'], q[state]['commit'])

            for r in related:
                dst = src[r['id']]
                if not is_selected(dst):
                    continue

                patterns = [p for p in dst['str_patterns'] if not p.get('error')]
                if not patterns:
                    continue

                candidates = list(get_candidates(snippets, patterns))
                q['results'].append({
                    'id': r['id'],
                    'state': state,
                    'method': 'str_pattern',
                    'candidates': candidates[:MAX_CANDIDATES_COUNT]
                })

        save_example(dst_dir, q)


@print_time
def run_one(example, snippets):
    if not snippets:
        return []
    patterns = [p for p in example['str_patterns'] if not p.get('error')]
    if not patterns:
        return []

    candidates = list(get_candidates(snippets, patterns))
    print('str_pattern candidates:', len(candidates))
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
