import json
import os
import re

from tqdm import tqdm

import subprocess

from tools.utils import safe, load_examples


@safe(1)
def run(src):
    command = ['semgrep', '--config', 'data/rules', '--json', src]

    try:
        res = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True
        )
        results = json.loads(res.stdout).r('results', [])
        if not results:
            return {}

        cwe_ids = set()
        for result in results:
            metadata = result.r('extra', {}).r('metadata', {})
            for cwe in metadata.r('cwe', []):
                m = re.search(r'CWE-\d+', cwe)
                if m:
                    cwe_ids.add(m[0])

        return {'cwe_ids': list(cwe_ids)}

    except subprocess.CalledProcessError as e:
        raise Exception('CalledProcessError:', e)


def main(language):
    examples = load_examples(language)

    states = []
    for q in examples:
        if q['states']:
            states.append((q['project'], q['before']['commit']))
            states.append((q['project'], q['after']['commit']))

    states = list(set(states))
    results = {}

    for p, c in tqdm(states):
        src = f'{work_dir}/src/{p}/{c}'
        if not os.path.exists(src):
            continue

        results[src] = run(src)

    with open(f'{work_dir}/semgrep.jsonl', 'w') as dst:
        for q in examples:
            if not q['states']:
                continue

            for state in ['before', 'after']:
                src = f'{work_dir}/src/{q["project"]}/{q[state]["commit"]}'
                dst.write(json.dumps({
                    'project': q['project'],
                    'commit': q[state]['commit'],
                    'state': state,
                    'published': q['published'],
                    'cwe_ids': q['cwe_ids'],
                    'cve_ids': q['cve_ids'],
                    'semgrep': results.get(src)
                }) + '\n')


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
