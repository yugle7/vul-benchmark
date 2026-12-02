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
        for s in q['states']:
            s['reachable'] = is_reachable(q['project'], s['commit'], q['branch'])

        s = q['states'][-1]
        q['after'] = {
            'commit': s['commit'],
            'date': s['date']
        }
        reachable = s['reachable']
        ancestors = [s['ancestor'] for s in q['states'] if s['reachable'] == reachable]
        if not ancestors:
            continue
        q['before'] = min(ancestors, key=lambda a: a['date'])
        save_example(dst_dir, q)


def run_one(example):
    for state in example['states']:
        state['reachable'] = is_reachable(
            example['project'], state['commit'], example['branch']
        )

    state = example['states'][-1]
    example['after'] = {
        'commit': state['commit'],
        'date': state['date'],
    }

    reachable = state['reachable']
    ancestors = [
        state['ancestor']
        for state in example['states']
        if state['reachable'] == reachable
    ]
    example['before'] = min(ancestors, key=lambda ancestor: ancestor['date'])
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
