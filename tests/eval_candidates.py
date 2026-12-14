"""Recall and precision of candidate selection (apply.run_one) on related pairs q -> r whose answer is known: the functions
r's fix changed. They should be candidates in r's vulnerable commit, and their fixed versions should not be in r's fixed one.
Pairs where q has no fix are left out: analyze has nothing to learn from them.

    python tests/eval_candidates.py [--limit N]

    recall     functions found / functions to find, in the vulnerable commit
    precision  functions found / candidates there; a lower bound, as other vulnerable functions count as mistakes
    per pair   candidates in the vulnerable commit
    fixed      fixed versions still among the candidates / fixed versions

The pipeline runs as in test_random_related.py, on all pairs instead of random ones, and the LLM is asked about every
preliminary candidate: about 40 prompts a pair. Embeddings, semgrep findings and LLM answers are cached in
$DATA_DIR/cache/eval, so a rerun pays only for prompts it has not seen; clear the folder after changing the embedding
model or the semgrep rules.
"""
import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from prepare.context import upload
from prompt.cache import DiskCache, cache_key
from tools.const import DATA_DIR
from tools.place import get_k
from tools.utils import load_examples

from analyze import main as analyze
from apply import main as apply, api_question, rules
from apply.snippet import embedder
from validate import main as validate

CACHE = f'{DATA_DIR}/cache/eval'
VECTORS, FINDINGS = f'{CACHE}/embeddings.npz', f'{CACHE}/semgrep.json'

answers = DiskCache(f'{CACHE}/question')
vectors, findings, asked = {}, {}, []


def truth(r, state):
    """Keys of the functions r's fix changed, as they are in r's commit of this state."""
    keys = {get_k(u[state]) for u in r.get('updates', []) if u.get('fixed')}
    return {k for k in keys if os.path.isdir(f'{DATA_DIR}/git/dst/{r["project"]}/{r[state]["commit"]}/{k}')}


def get_pairs():
    """q -> r where q has a fix to learn from and r's fixed functions are known."""
    examples = {q['id']: q for q in load_examples(f'{DATA_DIR}/res/python/related')}
    pairs = []
    for q in examples.values():
        if any(u.get('fixed') for u in q.get('updates', [])):
            for link in q.get('related', []):
                r = examples.get(link.get('id'))
                if r and not link.get('error') and truth(r, 'before'):
                    pairs.append((q, r))
    return pairs


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()


def get_embeddings(texts, compute=embedder.get_embeddings):
    """apply.snippet's embeddings, cached by text: a project is embedded once for all pairs and runs."""
    new = [t for t in dict.fromkeys(texts) if sha(t) not in vectors]
    if new:
        vectors.update(zip(map(sha, new), compute(new)))
    return np.array([vectors[sha(t)] for t in texts]) if texts else compute(texts)


def run_rules(name, keys, project, commit, run=rules.run_one):
    """semgrep's candidates, cached by commit: they do not depend on q."""
    key = f'{name}/{project}/{commit}'
    if key not in findings:
        findings[key] = run(name, keys, project, commit)
    return findings[key]


async def get_answers(prompts, get=api_question.get):
    """api_question's LLM answers, cached by model and prompt; a failed request is asked again next time."""
    keys = [cache_key(api_question.MODEL, p) for p in prompts]
    done = {i: answers.get(k) for i, k in enumerate(keys)}
    new = [i for i, d in done.items() if not d]
    for j, text, usage in await get([prompts[i] for i in new]):
        done[new[j]] = {'text': text, 'usage': usage}
        if text:
            answers.put(keys[new[j]], done[new[j]])
    return [(i, d['text'], d['usage'] if i in new else {}) for i, d in done.items()]


def question(example, snippets, run=api_question.run_one):
    """api_question.run_one that remembers what it gets: the preliminary candidates."""
    asked.append(set(snippets))
    return run(example, snippets)


def measure(pairs):
    for q in {q['id']: q for q, _ in pairs}.values():
        for state in ['before', 'after']:
            upload(q['project'], q[state]['commit'], q['language'])
        analyze.run_one(q)
        validate.run_one(q)

    n = Counter()
    for i, (q, r) in enumerate(pairs, 1):
        line = []
        for state in ['before', 'after']:
            upload(r['project'], r[state]['commit'], q['language'])
            final = {c['key'] for c in apply.run_one(q, r['project'], r[state]['commit'])}
            t = truth(r, state)
            n[state] += len(t)
            for stage, keys in [('preliminary', asked[-1]), ('final', final)]:
                n[stage, state] += len(keys)
                n[stage, state, 'found'] += len(keys & t)
            line.append(f'{state} {len(final & t)}/{len(t)} among {len(final)}')
        print(f'== {i}/{len(pairs)} {q["id"]} -> {r["id"]}:', ', '.join(line), flush=True)
    return n


def main(limit=None):
    pairs = get_pairs()
    if limit:
        pairs = random.Random(0).sample(pairs, min(limit, len(pairs)))

    os.makedirs(CACHE, exist_ok=True)
    if os.path.exists(VECTORS):
        z = np.load(VECTORS)
        vectors.update(zip(z['keys'], z['vecs']))
    if os.path.exists(FINDINGS):
        with open(FINDINGS) as f:
            findings.update(json.load(f))

    try:
        with patch.object(embedder, 'get_embeddings', get_embeddings), patch.object(rules, 'run_one', run_rules), \
                patch.object(api_question, 'get', get_answers), patch.object(api_question, 'run_one', question):
            n = measure(pairs)
    finally:  # an interrupted run keeps what it has embedded and scanned
        np.savez(f'{VECTORS}.tmp.npz', keys=np.array(list(vectors)), vecs=np.array(list(vectors.values())))
        os.replace(f'{VECTORS}.tmp.npz', VECTORS)
        with open(FINDINGS, 'w') as f:
            json.dump(findings, f)

    print(f'\n{len(pairs)} pairs, {n["before"]} functions to find')
    print(f'{"":12} {"recall":>7} {"precision":>9} {"per pair":>8} {"fixed":>6}')
    for stage in ['preliminary', 'final']:
        found, count = n[stage, 'before', 'found'], n[stage, 'before']
        print(f'{stage:12} {found / max(n["before"], 1):7.1%} {found / max(count, 1):9.1%} '
              f'{count / max(len(pairs), 1):8.1f} {n[stage, "after", "found"] / max(n["after"], 1):6.1%}')


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--limit', type=int, help='measure on this many random pairs instead of all of them')
    main(args.parse_args().limit)
