import os
from tqdm import tqdm
import subprocess

from tools.utils import safe, mkdir, load_examples


@safe()
def run(src, dst):
    command = [
        "semgrep", "scan",
        "--config", "src/rules",
        "--timeout", "60",
        "--sarif",
        "--output", dst,
        "--quiet",
        src
    ]

    try:
        subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True
        )

    except subprocess.CalledProcessError as e:
        raise Exception('CalledProcessError:', e)


def main(language):
    examples = load_examples(language)

    states = []
    for q in examples:
        if not q['states']:
            continue
        states.append((q['project'], q['before']['commit']))
        states.append((q['project'], q['after']['commit']))

    states = list(set(states))

    for p, c in tqdm(states):
        src = f'{work_dir}/src/{p}/{c}'
        if not os.path.exists(src):
            continue

        dst = f'{work_dir}/semgrep/{p}'
        if not os.path.exists(dst):
            mkdir(dst)

        dst = f'{dst}/{c}.sarif'
        if os.path.exists(dst):
            continue

        run(src, dst)

        with open(dst, encoding='utf-8') as f:
            t = f.read().replace(f'"{src}/', '"')
        with open(dst, 'w', encoding='utf-8') as f:
            f.write(t)


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
    main(args.language)
