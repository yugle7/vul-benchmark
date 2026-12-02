from tqdm import tqdm

from prepare.utils import get_is_code
from tools.const import DATA_DIR, print_module
from tools.load import get_data
from tools.utils import save_example, load_examples, mkdir


def get_value(project, language, is_code, data=None):
    data = data or get_data(project)

    try:
        value = {
            'language': data.get('language').lower().strip(),
            'branch': data['default_branch']
        }
        if value['language'] == language:
            value['files_count'] = sum(1 for f in data['files'] if is_code(f))

        return value
    except Exception as e:
        print(e)

    return None


keys = ['language', 'branch', 'files_count']


@print_module
def run_all(language, force=True):
    is_code = get_is_code(language)

    src_dir = f'{DATA_DIR}/res/{language}/severity,details'
    dst_dir = f'{DATA_DIR}/res/{language}/language,branch'

    mkdir(dst_dir, force)
    examples = load_examples(src_dir)

    values = {q['project']: None for q in examples}
    if not force:
        for q in load_examples(dst_dir):
            values[q['project']] = {k: q[k] for k in keys}

    projects = list(values.keys())
    for p in tqdm([p for p in projects if not values[p]]):
        values[p] = get_value(p, language, is_code)
    for p in tqdm([p for p in projects if not values[p]]):
        values[p] = get_value(p, language, is_code)

    for q in examples:
        value = values.get(q['project'])
        if value:
            q.update(value)
        save_example(dst_dir, q)


def run_one(example):
    if 'branch' in example:
        return

    project = example['project']
    language = example.get('language')

    data = None
    if not language:
        data = get_data(project)
        language = (data.get('language') or '').lower().strip()

    if not language:
        return

    value = get_value(project, language, get_is_code(language), data=data)
    if value:
        example.update(value)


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
