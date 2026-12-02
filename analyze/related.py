from tqdm import tqdm

from tools.const import print_module, DATA_DIR
from tools.utils import save_example, load_examples, mkdir

from prompt.related import Client

client = Client()


@print_module
def run_all(language, force=False):
    src_dir = f'{DATA_DIR}/res/{language}/fixed'
    dst_dir = f'{DATA_DIR}/res/{language}/related'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)

    for q in examples:
        q['related'] = []

    i = 0
    for q in tqdm(examples):
        i += 1
        cwe_ids = set(q['cwe_ids'])

        for r in examples[i:]:
            if not cwe_ids.intersection(r['cwe_ids']):
                continue

            res = client.get(q, r)
            if res and isinstance(res, dict):
                res['id'] = r['id']
                q['related'].append(res.copy())
                res['id'] = q['id']
                r['related'].append(res)

        q['related'].sort(key=lambda d: (d['similarity'], d['confidence']), reverse=True)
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
