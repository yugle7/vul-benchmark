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
FINDINGS = f'{CACHE}/rules.json'

answers = DiskCache(f'{CACHE}/question')
vectors, findings, asked, examples = {}, {}, [], {}


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()


def get_embeddings(texts, get=embedder.get):
    new = [t for t in dict.fromkeys(texts) if sha(t) not in vectors]
    if new:
        vectors.update(zip(map(sha, new), get(new)))
    return np.array([vectors[sha(t)] for t in texts]) if texts else get(texts)


def scan(roots, run=rules.scan):
    new = [root for root in roots if root not in findings]
    if new:
        found = run(new)
        findings.update({root: found.get(root, []) for root in new})
    return {root: findings[root] for root in roots}


async def get_answers(prompts, get=api_question.get):
    keys = [cache_key(api_question.MODEL, p) for p in prompts]
    done = {i: answers.get(k) for i, k in enumerate(keys)}
    new = [i for i, d in done.items() if not d]
    for j, text, usage in await get([prompts[i] for i in new]):
        done[new[j]] = {'text': text, 'usage': usage}
        if text:
            answers.put(keys[new[j]], done[new[j]])
    return [(i, d['text'], d['usage'] if i in new else {}) for i, d in done.items()]


def question(example, snippets, run=api_question.run_one):
    asked.append(set(snippets))
    return run(example, snippets)


def truth(r, state):
    keys = {get_k(u[state]) for u in r.get('updates', []) if u.get('fixed')}
    return {k for k in keys if os.path.isdir(f'{DATA_DIR}/git/dst/{r["project"]}/{r[state]["commit"]}/{k}')}


def known(r, state):
    others = [e for e in examples.values() if e['project'] == r['project'] and e['id'] != r['id']]
    return set().union(*(truth(e, state) for e in others if e.get(state, {}).get('commit') == r[state]['commit']))


def changed(r):
    before, after = (load_snippets(r['project'], r[s]['commit']) for s in ['before', 'after'])
    return {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}


def get_pairs():
    return [(q, examples[x['id']]) for q in examples.values() if any(u.get('fixed') for u in q.get('updates', []))
            for x in q.get('related', []) if x.get('id') in examples and not x.get('error') and truth(examples[x['id']], 'before')]


def run_one(q, r, n, groups):
    flagged = {}
    for state in ['before', 'after']:
        upload(r['project'], r[state]['commit'], q['language'])
        final = {c['key'] for c in apply.run_one(q, r['project'], r[state]['commit'])}
        t = truth(r, state)
        n[state] += len(t)
        n['preliminary', state] += len(asked[-1] & t)
        n['final', state] += len(final & t)
        flagged[state] = final - known(r, state)

    n['wrong'] += len(flagged['after'] - (changed(r) - truth(r, 'after')))
    reliable = not r['states'][0]['tag'].get('still_vulnerable')
    for group in ['all', (q['cwe_ids'] or ['?'])[0]] + ['reliable'] * reliable:
        groups[group] += 1
        groups[group, 'TP'] += bool(flagged['before'])
        groups[group, 'FP'] += bool(flagged['after'])


def run_all(language):
    examples.update({q['id']: q for q in load_examples(f'{DATA_DIR}/res/{language}/related')})
    os.makedirs(CACHE, exist_ok=True)
    if os.path.exists(VECTORS):
        z = np.load(VECTORS)
        vectors.update(zip(z['keys'], z['vecs']))
    if os.path.exists(FINDINGS):
        findings.update(json.load(open(FINDINGS)))

    pairs = get_pairs()
    n, groups = Counter(), Counter()
    try:
        with patch.object(embedder, 'get', get_embeddings), patch.object(rules, 'scan', scan), \
                patch.object(api_question, 'get', get_answers), patch.object(api_question, 'run_one', question):
            for q in {q['id']: q for q, _ in pairs}.values():
                for state in ['before', 'after']:
                    upload(q['project'], q[state]['commit'], q['language'])
                analyze.run_one(q)
                validate.run_one(q)

            for i, (q, r) in enumerate(pairs, 1):
                run_one(q, r, n, groups)
                print(f'{i}/{len(pairs)} {q["id"]} -> {r["id"]}', flush=True)
    finally:
        np.savez(VECTORS, keys=np.array(list(vectors)), vecs=np.array(list(vectors.values())))
        json.dump(findings, open(FINDINGS, 'w'))

    print(f'\nfunctions to find: {n["before"]}, among preliminary {n["preliminary", "before"] / max(n["before"], 1):.0%}, '
          f'among final {n["final", "before"] / max(n["before"], 1):.0%}')
    print(f'fixed versions among final: {n["final", "after"] / max(n["after"], 1):.0%}, '
          f'mistakes in fixed releases: {n["wrong"] / max(len(pairs), 1):.2f} a pair')

    print(f'\n{"":10} {"pairs":>5} {"recall":>6} {"precision":>9}')
    for group in sorted((g for g in groups if isinstance(g, str)), key=lambda g: -groups[g]):
        tp, fp = groups[group, 'TP'], groups[group, 'FP']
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
