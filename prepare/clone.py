import os

from tqdm import tqdm

from prepare.updates import get_change_states, get_change_commits
from tools.const import DATA_DIR, print_module
from tools.load import clone, checkout, get_files_count, get_lines_count
from tools.utils import copy_files, load_examples, save_example, mkdir, rmdir


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/reachable,before,after'
    dst_dir = f'{DATA_DIR}/res/{language}/files_count,lines_count'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)

    src = []
    for q in examples:
        states = get_change_states(q['states'])
        commits = get_change_commits(states)
        for c in commits:
            src.append((q['project'], c))

    src = sorted(set(src))

    files_count = {}
    lines_count = {}

    project = None

    for p, c in tqdm(src):
        k = f'{p}/{c}'
        dst = f'{DATA_DIR}/git/src/{k}'
        tmp = f'{DATA_DIR}/tmp/{p}'

        if project and project != p:
            try:
                rmdir(f'{DATA_DIR}/tmp/{project}')
            except Exception as e:
                print(e)

        if not os.path.exists(dst):
            if not clone(p, tmp) or not checkout(tmp, c):
                continue

            copy_files(tmp, dst, language)
            rmdir(tmp)

        files_count[k] = get_files_count(dst, language)
        lines_count[k] = get_lines_count(dst, language)

    for q in examples:
        p = q['project']
        for s in ['before', 'after']:
            if s not in q:
                continue

            c = q[s]['commit']
            k = f'{p}/{c}'

            count = files_count.get(k)
            if count:
                q[s]['files_count'] = count
            count = lines_count.get(k)
            if count:
                q[s]['lines_count'] = count

        if 'before' in q:
            save_example(dst_dir, q)


def run_one(example):
    language = example['language']
    project = example['project']

    states = get_change_states(example['states'])
    commits = get_change_commits(states)

    counts = {}
    for commit in commits:
        dst = f'{DATA_DIR}/git/src/{project}/{commit}'
        tmp = f'{DATA_DIR}/tmp/{project}'

        if not os.path.exists(dst):
            if not clone(project, tmp) or not checkout(tmp, commit):
                continue

            copy_files(tmp, dst, language)
            rmdir(tmp)

        counts[commit] = (
            get_files_count(dst, language),
            get_lines_count(dst, language),
        )

    for state in ['before', 'after']:
        if state not in example:
            continue

        count = counts.get(example[state]['commit'])
        if count:
            example[state]['files_count'], example[state]['lines_count'] = count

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
