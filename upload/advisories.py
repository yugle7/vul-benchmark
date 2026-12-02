import json

import requests
from time import time

from tools.load import headers
from tools.const import print_module, DATA_DIR
from tools.utils import mkdir


def get_ecosystem(language):
    if language == 'python':
        return 'pip'
    if language == 'java':
        return 'maven'
    raise NotImplementedError


@print_module
def run_all(language):
    ecosystem = get_ecosystem(language)

    work_dir = f'{DATA_DIR}/src/{ecosystem}'
    mkdir(work_dir)

    for type in ['reviewed']:
        url = f"https://api.github.com/advisories"
        params = {"per_page": 100, 'type': type, 'ecosystem': ecosystem}

        o = time()
        while url:
            response = requests.get(url, params=params, headers=headers)
            print(int(time() - o))
            for q in response.json():
                with open(f'{work_dir}/{q["ghsa_id"]}.json', 'w') as f:
                    json.dump(q, f)

            if "next" in response.links:
                url = response.links["next"]["url"]
                params = {}
            else:
                break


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
