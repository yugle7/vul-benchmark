from tqdm import tqdm

from prompt.str_pattern import Client
from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, save_example, mkdir

client = Client()


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/res/{language}/str_patterns'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)

    for q in tqdm(examples):
        p = []
        for u in q['updates']:
            if u.get('fixed'):
                p += client.get(q, u['before'], u['after'])
        if p:
            q['str_patterns'] = p
            save_example(dst_dir, q)


def run_one(example):
    patterns = []
    seen = []

    for update in example['updates']:
        if update.get('fixed'):
            for p in client.get(example, update['before'], update['after']):
                s = p.get('pattern')
                if s and s not in seen:
                    seen.append(s)
                    patterns.append(p)

    example['str_patterns'] = patterns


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
