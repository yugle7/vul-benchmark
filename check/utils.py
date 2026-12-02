from collections import defaultdict

import matplotlib.pyplot as plt
from scipy.signal import savgol_filter

from tools.const import DST_DIR
from tools.place import get_k
import pandas as pd


def get_score(c):
    return int(100 * c.get('confidence', 1) * c.get('similarity', 1))


def get_results(q):
    dst = {}

    for r in q.get('results', []):
        k = (q['id'], r['id'], r['state'])
        if r['candidates']:
            s = max(get_score(c) for c in r['candidates'])
            dst[k] = max(dst.get(k, 0), s)
        elif k not in dst:
            dst[k] = 0

    return dst.items()


def get_outputs(q, method):
    dst = {}

    for r in q.get('results', []):
        if r.get('model') != 'semgrep':
            continue
        k = (q['id'], r.get('id', ''), r['state'])
        candidates = [c for c in r['candidates'] if method in c] if method != 'all' else r['candidates']
        if candidates:
            print(candidates)
            for c in candidates:
                key = c.get('key', '')
                s = get_score(c)
                if k not in dst:
                    dst[k] = {key: s}
                elif key not in dst[k] or dst[k][key] < s:
                    dst[k][key] = s
        elif k not in dst:
            dst[k] = {}

    return dst.items()


def get_updated_keys(examples):
    keys = set()
    for q in examples:
        for u in q['updates']:
            if u.get('fixed'):
                keys.add(get_k(u['before']))
                keys.add(get_k(u['after']))
    return keys


def get_updated_results(q, keys):
    dst = {}

    for r in q.get('results', []):
        k = (q['id'], r['id'], r['state'])
        if r['candidates']:
            scores = [get_score(c) for c in r['candidates'] if c['key'] in keys]
            s = max(scores, default=0)
            dst[k] = max(dst.get(k, 0), s)

        elif k not in dst:
            dst[k] = 0

    return dst.items()


def save_png(title):
    plt.savefig(f'{DST_DIR}/{title}.png', dpi=300, bbox_inches='tight')


def save_csv(title, dst):
    pd.DataFrame.from_records(dst).to_csv(f'{DST_DIR}/{title}.csv', index=False, sep='\t')


def to_excel(k, v):
    print(f'{k}\t{v}'.replace('.', ','))


def get_recalls(dst, fpr, recall):
    for F in (0.05, 0.1, 0.15, 0.2, 0.25):
        R = 0
        for f, r in zip(fpr, recall):
            if f <= F:
                R = max(r, R)

        dst[f'{int(100 * F)}%'] = round(100 * R, 1)
    return dst


def smooth(values):
    return savgol_filter(values, window_length=11, polyorder=3) if len(values) > 20 else values


def get_paths(examples, key):
    if not key:
        return {}
    paths = defaultdict(set)
    for q in examples:
        paths[q[key]].update(u['before']['path'] for u in q['updates'] if u.get('fixed'))

    return paths


def get_answers(q, paths, key):
    dst = {}

    for a in q.get('answers', []):
        s = any(path.endswith(p) for path in paths[a[key]] for p in a['paths']) if key else 1
        a['score'] = a['score'] + s if a['score'] else 0
        assert set(q['cwe_ids']).intersection(a['cwe_ids'])

        k = (q['id'], a['id'], a['state'])
        dst[k] = max(dst[k], a['score']) if k in dst else a['score']

    return dst


LABELS = {
    "project": "локализация",
    "id": "точная локализация",
    "": "без локализации"
}
