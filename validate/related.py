from tqdm import tqdm

from tools.const import print_module, DATA_DIR
from tools.utils import save_example, load_examples


@print_module
def run_all(language):
    dst_dir = f'{DATA_DIR}/res/{language}/related'
    examples = load_examples(dst_dir)

    for q in tqdm(examples):
        q['related'].sort(key=lambda r: -r['similarity'])
        i = 0
        for r in q['related']:
            if r['confidence'] <= 5:
                r['error'] = 'unsure'
            elif r['similarity'] <= 5:
                r['error'] = 'other'
            else:
                i += 1
                if i >= 10:
                    r['error'] = 'excess'

        save_example(dst_dir, q)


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
