import json
import os

from tqdm import tqdm

from prepare.utils import get_extractor
from tools.const import DATA_DIR, print_module
from tools.load import clone, checkout
from tools.utils import get_paths, mkdir, load_examples, copy_files, rmdir


def walk(src, dst, language):
    mkdir(dst)

    for root, paths in get_paths(src, language).items():
        print("root:", root)
        print("paths:", len(paths))

        make(src, dst, paths, language)


def upload(project, commit, language):
    src = f'{DATA_DIR}/git/src/{project}/{commit}'

    if not os.path.exists(src):
        tmp = f'{DATA_DIR}/tmp/{project}/{commit}'
        clone(project, tmp)
        checkout(tmp, commit)
        copy_files(tmp, src, language)
        rmdir(tmp)

    dst = f'{DATA_DIR}/git/dst/{project}/{commit}'
    if not os.path.exists(dst):
        walk(src, dst, language)


def make(src, dst, paths, language):
    extractor = get_extractor(language)
    extractor.find_calls(src, paths)

    for m in extractor.methods:
        # if m.trivial:
        #     continue

        path = f"{dst}/{m.k}"
        mkdir(path)

        with open(f"{path}/context.txt", "w", encoding="utf-8") as f:
            f.write(extractor.get_context(m))

        with open(f"{path}/snippet.txt", "w", encoding="utf-8") as f:
            f.write(extractor.get_snippet(m))

        with open(f"{path}/place.json", "w", encoding="utf-8") as f:
            f.write(json.dumps(m.to_json(), ensure_ascii=False))


@print_module
def run_all(language, force=True):
    src_dir = f'{DATA_DIR}/res/{language}/files_count,lines_count'
    examples = load_examples(src_dir)

    states = []

    for q in examples:
        if q.get('before'):
            states.append((q['project'], q['before']['commit']))
        if q.get('after'):
            states.append((q['project'], q['after']['commit']))

    for p, c in tqdm(set(states)):
        src = f'{DATA_DIR}/git/src/{p}/{c}'
        dst = f'{DATA_DIR}/git/dst/{p}/{c}'

        if os.path.exists(src) and (force or not os.path.exists(dst)):
            try:
                walk(src, dst, language)
            except Exception as e:
                print(e)


def run_one(example):
    language = example['language']
    project = example['project']

    for state in ['before', 'after']:
        if state not in example:
            continue

        commit = example[state]['commit']
        src = f'{DATA_DIR}/git/src/{project}/{commit}'
        dst = f'{DATA_DIR}/git/dst/{project}/{commit}'

        if os.path.exists(src):
            walk(src, dst, language)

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
