import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyze import main as analyze
from apply import main as apply, api_question, rules
from apply.snippet import embedder
from prepare.context import upload
from prompt.cache import DiskCache, cache_key
from tools.const import DATA_DIR
from tools.place import get_k
from tools.utils import load_examples, load_snippets
from validate import main as validate

CACHE = f'{DATA_DIR}/cache/eval'
VECTORS = f'{CACHE}/embeddings.npz'
FINDINGS = f'{CACHE}/semgrep_rules.json'

answers = DiskCache(f'{CACHE}/question')
vectors = {}
findings = {}
asked = []
examples = {}


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()


def get_embeddings(texts, get=embedder.get):
    if not texts:
        return get(texts)

    new = {}
    for t in texts:
        if sha(t) not in vectors:
            new[sha(t)] = t

    if new:
        for key, vector in zip(new, get(list(new.values()))):
            vectors[key] = vector

    return np.array([vectors[sha(t)] for t in texts])


def scan(roots, name, run=rules.scan):
    cached = findings.setdefault(name, {})
    new = [root for root in roots if root not in cached]
    if new:
        found = run(new, name)
        for root in new:
            cached[root] = found.get(root, [])

    return {root: cached[root] for root in roots}


async def get_answers(prompts, get=api_question.get):
    keys = [cache_key(api_question.MODEL, p) for p in prompts]

    dst = []
    new = []
    for i, key in enumerate(keys):
        answer = answers.get(key)
        if answer:
            dst.append((i, answer['text'], {}))
        else:
            new.append(i)

    for j, text, usage in await get([prompts[i] for i in new]):
        i = new[j]
        dst.append((i, text, usage))
        if text:
            answers.put(keys[i], {'text': text, 'usage': usage})

    return dst


def question(example, snippets, run=api_question.run_one):
    asked.append(set(snippets))
    return run(example, snippets)


def truth(r, state):
    dst_dir = f'{DATA_DIR}/git/dst/{r["project"]}/{r[state]["commit"]}'

    dst = set()
    for u in r.get('updates', []):
        if u.get('fixed'):
            k = get_k(u[state])
            if os.path.isdir(f'{dst_dir}/{k}'):
                dst.add(k)
    return dst


def known(r, state):
    dst = set()
    for e in examples.values():
        if e['id'] == r['id'] or e['project'] != r['project']:
            continue
        if e.get(state, {}).get('commit') == r[state]['commit']:
            dst |= truth(e, state)
    return dst


def changed(r):
    before = load_snippets(r['project'], r['before']['commit'])
    after = load_snippets(r['project'], r['after']['commit'])
    return {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}


def get_pairs():
    pairs = []
    for q in examples.values():
        if not any(u.get('fixed') for u in q.get('updates', [])):
            continue

        for x in q.get('related', []):
            if x.get('error') or x.get('id') not in examples:
                continue

            r = examples[x['id']]
            if truth(r, 'before'):
                pairs.append((q, r))
    return pairs


def run_one(q, r, n, groups):
    flagged = {}
    for state in ['before', 'after']:
        project = r['project']
        commit = r[state]['commit']
        upload(project, commit, q['language'])

        candidates = apply.run_one(q, project, commit)
        final = {c['key'] for c in candidates}
        t = truth(r, state)

        n[state] += len(t)
        n['preliminary', state] += len(asked[-1] & t)
        n['final', state] += len(final & t)
        flagged[state] = final - known(r, state)

    n['wrong'] += len(flagged['after'] - (changed(r) - truth(r, 'after')))

    names = ['all', q['cwe_ids'][0] if q['cwe_ids'] else '?']
    if not r['states'][0]['tag'].get('still_vulnerable'):
        names.append('reliable')

    for group in names:
        groups[group] += 1
        groups[group, 'TP'] += bool(flagged['before'])
        groups[group, 'FP'] += bool(flagged['after'])


def run_all(language):
    for q in load_examples(f'{DATA_DIR}/res/{language}/related'):
        examples[q['id']] = q

    os.makedirs(CACHE, exist_ok=True)
    if os.path.exists(VECTORS):
        z = np.load(VECTORS)
        for key, vector in zip(z['keys'], z['vecs']):
            vectors[key] = vector
    if os.path.exists(FINDINGS):
        with open(FINDINGS) as f:
            findings.update(json.load(f))

    pairs = get_pairs()
    queries = {}
    for q, r in pairs:
        queries[q['id']] = q

    patch.object(embedder, 'get', get_embeddings).start()
    patch.object(rules, 'scan', scan).start()
    patch.object(api_question, 'get', get_answers).start()
    patch.object(api_question, 'run_one', question).start()

    n = Counter()
    groups = Counter()
    try:
        for q in queries.values():
            for state in ['before', 'after']:
                upload(q['project'], q[state]['commit'], q['language'])
            analyze.run_one(q)
            validate.run_one(q)

        for i, (q, r) in enumerate(pairs, 1):
            run_one(q, r, n, groups)
            print(f'{i}/{len(pairs)} {q["id"]} -> {r["id"]}', flush=True)
    finally:
        np.savez(VECTORS, keys=np.array(list(vectors)), vecs=np.array(list(vectors.values())))
        with open(FINDINGS, 'w') as f:
            json.dump(findings, f)

    total = max(n['before'], 1)
    print()
    print('functions to find:', n['before'])
    print(f'among preliminary: {n["preliminary", "before"] / total:.0%}')
    print(f'among final: {n["final", "before"] / total:.0%}')
    print(f'fixed versions among final: {n["final", "after"] / max(n["after"], 1):.0%}')
    print(f'mistakes in fixed releases: {n["wrong"] / max(len(pairs), 1):.2f} a pair')

    names = [g for g in groups if isinstance(g, str)]
    names.sort(key=lambda g: -groups[g])

    print(f'\n{"":10} {"pairs":>5} {"recall":>6} {"precision":>9}')
    for group in names:
        tp = groups[group, 'TP']
        fp = groups[group, 'FP']
        print(f'{group:10} {groups[group]:5} {tp / groups[group]:6.0%} {tp / max(tp + fp, 1):9.0%}')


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
