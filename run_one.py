import os

from apply import main as apply
from prepare.context import walk
from tools.const import DATA_DIR
from tools.load import checkout, clone
from tools.utils import copy_files, rmdir


def load(project, commit, language):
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


def find_candidates(example, project, commit):
    src = f'{DATA_DIR}/git/src/{project}/{commit}'

    if not os.path.exists(src):
        tmp = f'{DATA_DIR}/tmp/{project}/{commit}'
        clone(project, tmp)
        checkout(tmp, commit)
        copy_files(tmp, src, example['language'])
        rmdir(tmp)

    dst = f'{DATA_DIR}/git/dst/{project}/{commit}'
    if not os.path.exists(dst):
        walk(src, dst, example['language'])

    return apply.run_one(example, project, commit)
