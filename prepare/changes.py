from tqdm import tqdm

from prepare.utils import get_is_code
from tools.const import print_module, DATA_DIR, MAX_FILES_COUNT
from tools.load import add_changes, get_commit
from tools.utils import load_examples, save_example, mkdir


@print_module
def run_all(language, force=True):
    is_code = get_is_code(language)

    src_dir = f'{DATA_DIR}/res/{language}/language,branch'
    dst_dir = f'{DATA_DIR}/res/{language}/changes,commit'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)
    examples = [q for q in examples if q.get('language') == language and q['files_count'] <= MAX_FILES_COUNT]
    examples.sort(key=lambda q: q['project'])

    projects = {q['project'] for q in examples}
    commits = {p: get_commit(p) for p in tqdm(projects)}

    for q in tqdm(examples):
        add_changes(q['project'], q['states'] + q.get('references', []), is_code)  # the linked commits: hints to the fix
        q['commit'] = commits[q['project']]
        save_example(dst_dir, q)

def run_one(example):
    add_changes(example['project'], example['states'] + example.get('references', []), get_is_code(example['language']))
    # example['commit'] = get_commit(example['project'])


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
