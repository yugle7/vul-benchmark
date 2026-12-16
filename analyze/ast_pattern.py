from tqdm import tqdm

from prompt.ast_pattern import Client
from tools.ast import get_S
from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, save_example, mkdir

client = Client()


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/res/{language}/ast_patterns'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)
    S = get_S(language)

    for q in tqdm(examples):
        p = []
        for u in q['updates']:
            if u.get('fixed'):
                dst = client.get(q, u['before'], u['after'], S)
                if dst:
                    p.append(dst)

        if p:
            q['ast_patterns'] = p
            save_example(dst_dir, q)


def run_one(example):
    patterns = []
    seen = []

    S = get_S(example['language'])
    for update in example['updates']:
        if update.get('fixed'):
            p = client.get(example, update['before'], update['after'], S)
            if p:
                s = p.get('pattern')
                if s and s not in seen:
                    seen.append(s)
                    patterns.append(p)

    example['ast_patterns'] = patterns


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
