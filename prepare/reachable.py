from tqdm import tqdm

from tools.const import print_module, DATA_DIR
from tools.load import is_reachable
from tools.utils import load_examples, save_example, mkdir


@print_module
def run_all(language):
    src_dir = f'{DATA_DIR}/res/{language}/changes,commit'
    dst_dir = f'{DATA_DIR}/res/{language}/reachable,before,after'
    mkdir(dst_dir)

    examples = load_examples(src_dir)

    for q in tqdm(examples):
        save_example(dst_dir, run_one(q))


def run_one(example):
    """One vulnerable range: the default branch's, otherwise the newest; before and after are its two releases."""
    for s in example['states']:
        s['reachable'] = is_reachable(example['project'], s['commit'], example['branch'])

    s = max(example['states'], key=lambda s: (s['reachable'], s['date']))
    example['states'] = [s]
    example['before'] = s['ancestor']
    example['after'] = {'commit': s['commit'], 'date': s['date']}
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
