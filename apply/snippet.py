from __future__ import annotations

import os

import numpy as np

from tqdm import tqdm

from tools.const import is_selected, print_module, MAX_CANDIDATES_COUNT, DATA_DIR, print_time
from tools.const import EMBED_DIR, EMBED_ATTN, EMBED_DTYPE, EMBED_BATCH_SIZE
from tools.utils import load_snippets, get_related, mkdir, get_snippets
from tools.utils import load_examples, save_example


def normalize_embeddings(embeddings: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    # Избегаем деления на ноль
    norms[norms == 0] = 1
    return embeddings / norms


def get_device():
    import torch

    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


class Embedder:
    model_name: str = "jinaai/jina-code-embeddings-0.5B"
    device = None

    batch_size: int = 32
    similarity = 0.6

    embeddings = []
    keys = []

    def __init__(self):
        import torch
        from transformers import AutoModel, AutoTokenizer

        if self.device is None:
            self.device = get_device()

        dtype = torch.float16 if self.device == "mps" else torch.float32
        self.model = AutoModel.from_pretrained(self.model_name, trust_remote_code=True, dtype=dtype).to(self.device)
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, trust_remote_code=True)
        self.model.eval()

    def set_embeddings(self, snippets: dict[str, str]):
        self.embeddings = self.get_embeddings(list(snippets.values()))
        self.keys = list(snippets.keys())

    def get_embeddings(self, snippets: list[str]) -> np.ndarray:
        if len(snippets) < 2 * self.batch_size:
            return normalize_embeddings(self.encode_batch(snippets))

        embeddings = []

        for i in range(0, len(snippets), self.batch_size):
            batch = snippets[i: i + self.batch_size]
            embeddings.append(self.encode_batch(batch))

        embeddings = np.vstack(embeddings)
        return normalize_embeddings(embeddings)

    def encode_batch(self, snippets: list[str]) -> np.ndarray:
        import torch

        inputs = self.tokenizer(
            snippets,
            return_tensors="pt",
            truncation=True,
            padding=True,
            max_length=512
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model(**inputs)
            embeddings = outputs.last_hidden_state

            attention_mask = inputs['attention_mask'].unsqueeze(-1).float()
            sum_embeddings = torch.sum(embeddings * attention_mask, dim=1)
            sum_mask = torch.clamp(attention_mask.sum(dim=1), min=1e-9)
            mean_embeddings = sum_embeddings / sum_mask

            return mean_embeddings.cpu().numpy()

    def run(self, snippets: list[str]):
        embeddings = self.get_embeddings(snippets)

        similarities = self.embeddings @ embeddings.T
        res = zip(np.argmax(similarities, axis=1), np.max(similarities, axis=1))

        for key, (j, s) in zip(self.keys, res):
            if s > self.similarity:
                yield {
                    'similarity': float(s),
                    'snippet': snippets[j],
                    'key': key,
                }


class BaseEmbedder:
    model_name: str = "claudios/unixcoder-base"
    device = None

    batch_size: int = 32
    similarity = 0.6
    top = 10  # the closest functions are candidates even below the threshold: across projects similarity is low

    embeddings = []
    keys = []

    def __init__(self):
        from transformers import AutoModel, AutoTokenizer

        if self.device is None:
            self.device = get_device()

        self.model = AutoModel.from_pretrained(self.model_name).to(self.device)
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model.eval()

    def set_embeddings(self, snippets: dict[str, str]):
        self.embeddings = self.get_embeddings(list(snippets.values()))
        self.keys = list(snippets.keys())

    def get_embeddings(self, snippets: list[str]) -> np.ndarray:
        if len(snippets) < 2 * self.batch_size:
            return normalize_embeddings(self.encode_batch(snippets))

        embeddings = []

        for i in range(0, len(snippets), self.batch_size):
            batch = snippets[i: i + self.batch_size]
            embeddings.append(self.encode_batch(batch))

        embeddings = np.vstack(embeddings)
        return normalize_embeddings(embeddings)

    def encode_batch(self, snippets: list[str]) -> np.ndarray:
        import torch

        inputs = self.tokenizer(
            snippets,
            return_tensors="pt",
            truncation=True,
            padding=True,
            max_length=512
        ).to(self.device)
        with torch.no_grad():
            outputs = self.model(**inputs)
            return outputs.last_hidden_state.mean(dim=1).cpu().numpy()

    def run(self, snippets: list[str]):
        embeddings = self.get_embeddings(snippets)

        similarities = self.embeddings @ embeddings.T
        best = similarities.max(axis=1)
        top = set(np.argsort(-best)[:self.top].tolist())

        for i, (key, j, s) in enumerate(zip(self.keys, similarities.argmax(axis=1), best)):
            if s > self.similarity or i in top:
                yield {
                    'similarity': float(s),
                    'snippet': snippets[j],
                    'key': key,
                }


class SnippetEmbedder(BaseEmbedder):
    MODEL_PATH = EMBED_DIR  # the settings and their memory limits: tools.const
    model_name = MODEL_PATH
    max_length = 1024
    batch_size = EMBED_BATCH_SIZE
    attn_implementation = EMBED_ATTN
    dtype = EMBED_DTYPE

    def __init__(self):
        super().__init__()
        import torch
        from transformers import AutoModel, AutoTokenizer

        if not os.path.exists(self.MODEL_PATH):
            raise FileNotFoundError(self.MODEL_PATH)

        self.device = get_device()
        self.tokenizer = AutoTokenizer.from_pretrained(self.MODEL_PATH, trust_remote_code=True)
        self.model = AutoModel.from_pretrained(
            self.MODEL_PATH,
            torch_dtype=getattr(torch, self.dtype),
            trust_remote_code=True,
            attn_implementation=self.attn_implementation,
            device_map=self.device,
        ).to(self.device)
        self.model.eval()

    @staticmethod
    def last_token_pool(hidden_states, attention_mask):
        import torch

        lengths = attention_mask.sum(dim=1) - 1
        return hidden_states[torch.arange(hidden_states.size(0), device=hidden_states.device), lengths]

    def encode_batch(self, snippets: list[str]) -> np.ndarray:
        import torch

        inputs = self.tokenizer(
            snippets,
            return_tensors='pt',
            truncation=True,
            padding=True,
            max_length=self.max_length,
        ).to(self.device)

        with torch.inference_mode():
            outputs = self.model(**inputs)
            embeddings = self.last_token_pool(outputs.last_hidden_state, inputs['attention_mask'])
            embeddings = torch.nn.functional.normalize(embeddings.float(), p=2, dim=1)
            return embeddings.cpu().numpy()

    def get(self, snippets: list[str]) -> np.ndarray:
        return self.get_embeddings(snippets)


embedder = SnippetEmbedder()


@print_module
def run_all(language):
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/dst/{language}/similarity'
    mkdir(dst_dir, True)

    examples = load_examples(src_dir)
    src = {q['id']: q for q in examples}

    for q in tqdm(examples):
        related = [r for r in get_related(q) if r['id'] in src]
        if not related:
            continue

        for state in ['before', 'after']:
            snippets = load_snippets(q['project'], q[state]['commit'])
            embedder.set_embeddings(snippets)

            for r in related:
                dst = src[r['id']]
                if not is_selected(dst):
                    continue

                snippets = [s['vulnerable_snippet'] for s in dst['snippets'] if not s.get('error')]
                if not snippets:
                    continue

                candidates = list(embedder.run(snippets))
                q['results'].append({
                    'id': r['id'],
                    'state': state,
                    'method': embedder.model_name,
                    'candidates': candidates[:MAX_CANDIDATES_COUNT]
                })

        save_example(dst_dir, q)


@print_time
def run_one(example, snippets):
    generated = [s['vulnerable_snippet'] for s in example.get('snippets', []) if not s.get('error')]
    real = get_snippets(example, 'before')  # the example's own vulnerable functions
    if not snippets or not (generated or real):
        return []

    embedder.set_embeddings(snippets)
    # each list gets its own top: one shared top finds fewer
    candidates = [c for queries in (generated, real) if queries for c in embedder.run(queries)]
    print('snippet candidates:', len(candidates))
    return [c['key'] for c in candidates]


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
    run_all(args.language)
