from tqdm import tqdm

from prompt.fixed import Client
from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, save_example, mkdir

client = Client()


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/context,snippet'
    dst_dir = f'{DATA_DIR}/res/{language}/fixed'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)

    for q in tqdm(examples):
        for u in q['updates']:
            before = u['before']
            after = u['after']
            if before.get('snippet') and after.get('snippet'):
                u.update(client.get(q, before, after))
                save_example(dst_dir, q)


def run_one(example):
    for u in example['updates']:
        before = u['before']
        after = u['after']
        if before.get('snippet') and after.get('snippet'):
            u.update(client.get(example, before, after))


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
