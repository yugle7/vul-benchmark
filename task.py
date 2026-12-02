import json

from tools.utils import load_examples
from tools.const import TOP_CWES, is_selected


def run_all(language):
    examples = load_examples(language)

    dst = []
    tmp = {}
    for u in examples:
        tmp[u['id']] = u

    n = 0
    s = 0
    for q in examples:
        vulnerability = {k: v for k, v in q.items() if k in [
            'id', 'cve_ids', 'cwe_ids', 'details', 'summary', 'project', 'before', 'after'
        ]}
        if not is_selected(vulnerability):
            continue
        snippets = []
        contexts = []
        for u in q['updates']:
            if u.get('fixed'):
                snippets.append({
                    'before': u['before']['snippet'],
                    'after': u['after']['snippet'],
                })
                contexts.append({
                    'before': u['before']['context'],
                    'after': u['after']['context'],
                })
        vulnerability['snippets'] = snippets
        vulnerability['contexts'] = contexts
        if len(snippets) == 0:
            n += 1
            continue
        s += 1

        for task in q['related']:
            if 'error' in task:
                continue
            y = tmp[task['id']]
            task['project'] = y['project']

            for state in ['before', 'after']:
                task['commit'] = y[state]['commit']
                task['state'] = state
                dst.append({'vulnerability': vulnerability, 'task': task.copy()})

            # самое актуальное состояние
            task['commit'] = q['commit']
            task['state'] = ''
            dst.append({'vulnerability': vulnerability, 'task': task.copy()})

    print(n, s)
    print('tasks:', len(dst))

    with open('src/tasks.jsonl', 'w', encoding='utf-8') as f:
        for u in dst:
            f.write(json.dumps(u, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
