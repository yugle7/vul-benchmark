import json
import os

from tqdm import tqdm

from tools.const import DATA_DIR, print_module, YEARS, SEVERITIES
from tools.load import get_tag_commit
from tools.utils import save_example
from upload.advisories import get_ecosystem
from upload.advisory import get_reference_commits, get_fix_states, get_project, has_patched_version


def get_cvss(advisory):
    dst = [(s['vector_string'], s['score']) for s in advisory['cvss_severities'].values() if s['score']]
    if not dst:
        return None
    value, score = max(dst)
    return {'value': value, 'score': score}


@print_module
def run_all(language):
    n = 0

    ecosystem = get_ecosystem(language)

    dst_dir = f'{DATA_DIR}/res/{language}/severity,details'
    os.makedirs(dst_dir, exist_ok=True)

    src_dir = f'{DATA_DIR}/src/{ecosystem}'
    for file in tqdm(os.listdir(src_dir)):
        if file.endswith('.json'):
            with (open(f'{src_dir}/{file}', encoding='utf-8') as src):
                advisory = json.load(src)

                if advisory['published_at'][:4] not in YEARS:
                    continue

                if advisory['severity'] not in SEVERITIES:
                    continue

                project = get_project(advisory)
                if not project:
                    n += 1
                    continue

                if not has_patched_version(advisory):
                    n += 1
                    continue

                tag_commit = get_tag_commit(project)
                if not tag_commit:
                    n += 1
                    continue

                commits = get_reference_commits(project, advisory)
                states = get_fix_states(advisory, project, tag_commit, commits)
                if not states:
                    n += 1
                    continue

                dst = {
                    'id': advisory['ghsa_id'],
                    'cve_ids': [advisory['cve_id']] if advisory['cve_id'] else [],
                    'cwe_ids': [q['cwe_id'] for q in advisory['cwes']],
                    'project': project,
                    'published': advisory['published_at'],
                    'details': advisory['description'],
                    'commits': commits,
                    'severity': advisory['severity'],
                    'reviewed': advisory['type'] == 'reviewed',
                    'cvss': get_cvss(advisory),
                    'states': states
                }

                if 'summary' in advisory:
                    dst['summary'] = advisory['summary']

                save_example(dst_dir, dst)

    print(n)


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

