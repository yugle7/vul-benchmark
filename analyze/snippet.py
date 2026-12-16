from tqdm import tqdm

from prompt.snippet import Client
from tools.const import print_module, DATA_DIR, print_time
from tools.utils import load_examples, save_example, mkdir

client = Client()


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/res/{language}/snippets'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)

    for q in tqdm(examples):
        s = []
        for u in q['updates']:
            if u.get('fixed'):
                s += client.get(q, u['before'], u['after'])
        if s:
            q['snippets'] = s
            save_example(dst_dir, q)


@print_time
def run_one(example):
    snippets = []
    seen = []

    for u in example['updates']:
        if u.get('fixed'):
            for p in client.get(example, u['before'], u['after']):
                s = p.get('vulnerable_snippet')
                if s and s not in seen:
                    seen.append(s)
                    snippets.append(p)

    example['snippets'] = snippets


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
