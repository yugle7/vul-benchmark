from tqdm import tqdm

from tools.const import DATA_DIR, print_module

from tools.place import get_k
from tools.utils import save_example, load_examples, mkdir


def load_context(q: dict, update: dict) -> bool:
    work_dir = f'{DATA_DIR}/git/dst/{q["project"]}'

    for state in ['before', 'after']:
        c = q[state]['commit']
        m = update[state]
        k = get_k(m)

        try:
            with open(f'{work_dir}/{c}/{k}/context.txt', encoding='utf-8') as src:
                m['context'] = src.read()
            with open(f'{work_dir}/{c}/{k}/snippet.txt', encoding='utf-8') as src:
                m['snippet'] = src.read()

        except FileNotFoundError:
            return False

    return True


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/updates'
    dst_dir = f'{DATA_DIR}/res/{language}/context,snippet'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)

    for q in tqdm(examples):
        for u in q['updates']:
            if not load_context(q, u):
                print(q['project'], '->', u['before']['path'])
                continue

        save_example(dst_dir, q)


def run_one(example):
    for update in example['updates']:
        if not load_context(example, update):
            print(example['project'], '->', update['before']['path'])
    return example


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
