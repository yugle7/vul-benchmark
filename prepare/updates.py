from __future__ import annotations

import os
import re
from cmath import log
from collections import defaultdict
from heapq import nsmallest, nlargest

import numpy as np

from prepare.utils import get_extractor
from tools.const import DATA_DIR, print_module, EMBED_DIR, EMBED_ATTN, EMBED_DTYPE, EMBED_BATCH_SIZE
from tools.utils import load_examples, save_example, get_hash, mkdir, example_exists, get_device, get_fix_commits

from tqdm import tqdm

import torch
from transformers import AutoTokenizer, AutoModel


def get_changed_lines(patch: str) -> tuple[list[int], list[int]]:
    before = []
    after = []
    b = a = 0

    for l in patch.splitlines():
        if l.startswith('@'):
            m = re.split(r'@@\s+-(\d+),?(?:\d+)?\s+\+(\d+),?(?:\d+)?\s+@@', l)
            b = int(m[1]) - 1
            a = int(m[2]) - 1
        elif l.startswith(' '):
            a += 1
            b += 1
        elif l.startswith('+'):
            after.append(a)
            a += 1
        elif l.startswith('-'):
            before.append(b)
            b += 1

    return before, after


def get_change_states(states: list[dict]) -> list[dict]:
    reachable = states[-1]['reachable']
    return [s for s in states if 'changes' in s and s['reachable'] == reachable]


def get_changed_paths(states: list[dict], n=16) -> list[str]:
    scores = defaultdict(float)

    for s in states:
        for change in s['changes']:
            path = change['filename']
            if change['status'] != 'modified':
                scores[path] += 2
                continue
            before, after = get_changed_lines(change['patch'])
            scores[path] += log(1 + len(before)).real
            scores[path] += log(1 + len(after)).real

    if len(scores) <= n:
        return list(scores.keys())

    scores = [(score, path) for path, score in scores.items()]
    return [path for score, path in nlargest(n, scores)]


def get_change_commits(states: list[dict]) -> list[str]:
    dst = {}

    for s in states:
        dst[s['commit']] = s['date']
        a = s['ancestor']
        dst[a['commit']] = a['date']

    return [c for c, d in sorted(dst.items(), key=lambda q: q[1]) if c]


def select_paths(src: str, paths: list[str]):
    dst = []
    for root, dirs, files in os.walk(src):
        for file in files:
            path = (root + '/' + file).removeprefix(src + '/')
            if path in paths:
                dst.append(path)
    return dst


def get_state_extractors(work_dir: str, commits: list[str], paths: list[str], language: str) -> list:
    if len(commits) < 2:
        print(f'{work_dir}: {len(commits)} < 2')
        return None

    extractors = []
    for commit in commits:
        src_dir = f'{work_dir}/{commit}'
        if not os.path.exists(src_dir):
            print(src_dir, "doesn't exist")
            return None

        extractor = get_extractor(language)
        extractor.find_methods(src_dir, select_paths(src_dir, paths))
        extractors.append(extractor)

    return extractors


def get_changed_methods(states: list[dict], extractors: list, commits: list[str]):
    keys = set()

    for s in states:
        i = commits.index(s['ancestor']['commit'])
        j = commits.index(s['commit'])

        before = extractors[i]
        after = extractors[j]

        for change in s['changes']:
            if 'patch' in change:
                changed_lines = get_changed_lines(change['patch'])
                for e, lines in zip((before, after), changed_lines):
                    for m in e.methods:
                        if m.k in keys or m.path != change['filename']:
                            continue
                        for i in lines:
                            if m.start <= i <= m.end:
                                keys.add(m.k)
                                break
            else:
                for e in (before, after):
                    for m in e.methods:
                        if m.path == change['filename']:
                            keys.add(m.k)

    methods = []
    for depth, e in enumerate(extractors):
        for m in e.methods:
            if m.k in keys:
                m.snippet = e.get_snippet(m)
                m.depth = depth
                methods.append(m)

    return methods


class Embedder:
    file_paths: list[str] = []
    model_name = "claudios/unixcoder-base"
    batch_size = 16

    def __init__(self):
        from transformers import AutoModel, AutoTokenizer

        self.model = AutoModel.from_pretrained(self.model_name)
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model.eval()

    def get(self, texts: list[str]) -> np.ndarray:
        import torch

        embeddings = []
        for i in range(0, len(texts), self.batch_size):
            batch_texts = texts[i:i + self.batch_size]
            inputs = self.tokenizer(
                batch_texts, return_tensors="pt", truncation=True, padding=True, max_length=512
            )
            with torch.no_grad():
                outputs = self.model(**inputs)
                batch_embeddings = outputs.last_hidden_state.mean(dim=1).numpy()
                embeddings.append(batch_embeddings)

        return np.concatenate(embeddings, axis=0)


class StarEmbedder:
    model_name = "Salesforce/codet5p-110m-embedding"
    batch_size = 64
    device = None

    def __init__(self):
        from transformers import AutoModel, AutoTokenizer

        if self.device is None:
            self.device = get_device()

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name,
            trust_remote_code=True
        )
        self.model = AutoModel.from_pretrained(
            self.model_name,
            trust_remote_code=True
        ).to(self.device)
        self.model.eval()

    def get(self, texts: list[str]) -> np.ndarray:
        import torch

        embeddings = []

        for i in range(0, len(texts), self.batch_size):
            inputs = self.tokenizer(
                texts[i:i + self.batch_size],
                return_tensors="pt",
                truncation=True,
                padding=True,
                max_length=512
            ).to(self.device)

            with torch.inference_mode():
                batch_embeddings = self.model(**inputs)

            embeddings.append(batch_embeddings.cpu().numpy())

        return np.concatenate(embeddings)


class CodeEmbedder:
    model_name = "jinaai/jina-code-embeddings-0.5b"
    batch_size = 32
    max_length = 1024
    device = None

    def __init__(self):
        import torch
        from transformers import AutoModel, AutoTokenizer

        if self.device is None:
            self.device = get_device()

        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model = AutoModel.from_pretrained(self.model_name, torch_dtype=torch.bfloat16).to(self.device)
        # self.model = AutoModelForCausalLM.from_pretrained(self.model_name, torch_dtype=torch.bfloat16).to(self.device)
        self.model.eval()

    @staticmethod
    def last_token_pool(hidden_states: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        import torch

        sequence_lengths = attention_mask.sum(dim=1) - 1
        return hidden_states[
            torch.arange(hidden_states.size(0), device=hidden_states.device),
            sequence_lengths
        ]

    def get(self, texts: list[str]) -> np.ndarray:
        import torch

        embeddings = []

        for i in range(0, len(texts), self.batch_size):
            inputs = self.tokenizer(
                texts[i:i + self.batch_size],
                return_tensors="pt",
                truncation=True,
                padding=True,
                max_length=self.max_length
            ).to(self.device)

            with torch.inference_mode():
                outputs = self.model(**inputs)

                batch_embeddings = self.last_token_pool(outputs.last_hidden_state, inputs["attention_mask"])
                # batch_embeddings = batch_embeddings[:, :256]
                batch_embeddings = torch.nn.functional.normalize(batch_embeddings.float(), p=2, dim=1)

            embeddings.append(batch_embeddings.cpu().numpy())

        return np.concatenate(embeddings, axis=0)


class SnippetEmbedder:
    MODEL_PATH = EMBED_DIR  # the settings and their memory limits: tools.const
    batch_size = EMBED_BATCH_SIZE
    attn_implementation = EMBED_ATTN
    dtype = EMBED_DTYPE

    max_length = 1024
    device = get_device()

    def __init__(self):
        if not os.path.exists(self.MODEL_PATH):
            raise FileNotFoundError(self.MODEL_PATH)

        self.tokenizer = AutoTokenizer.from_pretrained(self.MODEL_PATH, trust_remote_code=True)

        self.model = AutoModel.from_pretrained(
            self.MODEL_PATH,
            torch_dtype=getattr(torch, self.dtype),
            trust_remote_code=True,
            attn_implementation=self.attn_implementation,
            device_map=self.device
        ).to(self.device)

        self.model.eval()

    @staticmethod
    def last_token_pool(hidden_states: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        sequence_lengths = attention_mask.sum(dim=1) - 1
        return hidden_states[
            torch.arange(hidden_states.size(0), device=hidden_states.device),
            sequence_lengths
        ]

    def get(self, texts: list[str]) -> np.ndarray:
        embeddings = []

        for i in range(0, len(texts), self.batch_size):
            inputs = self.tokenizer(
                texts[i:i + self.batch_size],
                return_tensors="pt",
                truncation=True,
                padding=True,
                max_length=self.max_length
            ).to(self.device)

            with torch.inference_mode():
                outputs = self.model(**inputs)

                batch_embeddings = self.last_token_pool(
                    outputs.last_hidden_state,
                    inputs["attention_mask"]
                )

                batch_embeddings = torch.nn.functional.normalize(
                    batch_embeddings.float(),
                    p=2,
                    dim=1
                )

            embeddings.append(batch_embeddings.cpu().numpy())

        return np.concatenate(embeddings, axis=0)


class Randomer:
    n = 3

    def get(self, texts: list[str]) -> np.ndarray:
        return np.random.random((len(texts), self.n))


embedder = None


def get_embedder():
    global embedder
    if embedder is None:
        embedder = SnippetEmbedder()
    return embedder


def get_distances(methods):
    from sklearn.metrics.pairwise import cosine_distances

    embeddings = get_embedder().get([m.snippet for m in methods])
    distances = cosine_distances(embeddings)

    for i, b in enumerate(methods):
        d = distances[i]
        for j in range(i + 1, len(methods)):
            a = methods[j]
            if b.depth >= a.depth:
                d[j] = 1
            elif a.k == b.k:
                d[j] /= 32
            elif a.psni == b.psni:
                d[j] /= 8
            elif a.psn == b.psn:
                d[j] /= 4
            elif a.psi == b.psi:
                d[j] /= 2

    return distances


def get_method_updates(methods, beams=3, distance=0.2):
    distances = get_distances(methods)

    e = []
    for i, b in enumerate(methods):
        t = [(distances[i][j], j) for j in range(i + 1, len(methods)) if distances[i][j] < distance]
        for d, j in nsmallest(beams, t):
            e.append((d, i, j))

    s = {}
    for d, i, j in sorted(e):
        if i in s:
            continue
        while j in s:
            s[j], j = None, s[j]
        s[i] = j

    for i in sorted(s.keys()):
        j = s[i]
        while j in s:
            s[j], j = None, s[j]
        s[i] = j

    dst = []
    for i, j in s.items():
        if j:
            b = methods[i]
            a = methods[j]
            if get_hash(a.snippet) != get_hash(b.snippet):
                dst.append({
                    'before': b.to_json(),
                    'after': a.to_json()
                })
    return dst


@print_module
def run_all(language, force=False):
    src_dir = f'{DATA_DIR}/res/{language}/files_count,lines_count'
    dst_dir = f'{DATA_DIR}/res/{language}/updates'
    mkdir(dst_dir, force)

    examples = load_examples(src_dir)
    examples.sort(key=lambda q: q['project'])

    n = 0
    for q in tqdm(examples):
        if not force and example_exists(dst_dir, q):
            continue

        states = get_change_states(q['states'])
        if not states:
            continue
        commits = get_change_commits(states)
        if not commits:
            continue
        fixes = get_fix_commits(states) or states  # a release diff also changes functions unrelated to the fix
        paths = get_changed_paths(fixes)
        if not paths:
            continue

        extractors = get_state_extractors(f'{DATA_DIR}/git/src/{q["project"]}', commits, paths, language)
        if not extractors:
            continue

        methods = get_changed_methods(fixes, extractors, commits)
        if not methods:
            continue

        q['updates'] = get_method_updates(methods)
        n += len(q['updates'])
        save_example(dst_dir, q)

    print('updates:', n)


def run_one(example):
    language = example['language']
    project = example['project']

    states = get_change_states(example['states'])
    if not states:
        return example

    commits = get_change_commits(states)
    if not commits:
        return example

    fixes = get_fix_commits(states) or states  # a release diff also changes functions unrelated to the fix
    paths = get_changed_paths(fixes)
    if not paths:
        return example

    extractors = get_state_extractors(
        f'{DATA_DIR}/git/src/{project}', commits, paths, language
    )
    if not extractors:
        return example

    methods = get_changed_methods(fixes, extractors, commits)
    if not methods:
        return example

    example['updates'] = get_method_updates(methods)
    return example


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
