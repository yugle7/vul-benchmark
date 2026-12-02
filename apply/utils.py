import json
import os

from tools.utils import mkdir


def read_methods(work_dir: str, project: str, commit: str) -> list[dict]:
    dst_dir = f'{work_dir}/dst/{project}/{commit}'

    dst = []
    for id in os.listdir(dst_dir):
        if '.' in id:
            continue
        with open(f'{dst_dir}/{id}/place.json') as src:
            q = json.load(src)
            q['id'] = id

        with open(f'{dst_dir}/{id}/snippet.txt') as src:
            q['snippet'] = src.read()

        dst.append(q)

    print('methods:', len(dst))
    return dst



def save_results(methods: list[dict], dst_dir: str) -> None:
    mkdir(dst_dir)

    for m in methods:
        if 'results' in m:
            folder = f'{dst_dir}/{m.pop('id')}'
            os.mkdir(folder)
            with open(f'{folder}/snippet.txt', 'w') as dst:
                dst.write(m.pop('snippet'))
            with open(f'{folder}/results.json', 'w') as dst:
                json.dump(m.pop('results'), dst)
            with open(f'{folder}/place.json', 'w') as dst:
                json.dump(m, dst)
