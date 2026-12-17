import os

import numpy as np
from tqdm import tqdm

from tools.const import is_selected, print_module, DATA_DIR, print_time
from tools.const import EMBED_DIR, EMBED_ATTN, EMBED_DTYPE, EMBED_BATCH_SIZE
from tools.utils import load_examples, load_snippets, get_related, get_snippets, get_device


class SnippetEmbedder:
    max_length = 1024
    batch_size = EMBED_BATCH_SIZE
    similarity = 0.6
    top = 10  # the closest functions are candidates even below the threshold: across projects similarity is low

    def __init__(self):
        import torch
        from transformers import AutoModel, AutoTokenizer

        if not os.path.exists(EMBED_DIR):
            raise FileNotFoundError(EMBED_DIR)

        self.device = get_device()
        self.tokenizer = AutoTokenizer.from_pretrained(EMBED_DIR, trust_remote_code=True)
        self.model = AutoModel.from_pretrained(
            EMBED_DIR,
            torch_dtype=getattr(torch, EMBED_DTYPE),
            trust_remote_code=True,
            attn_implementation=EMBED_ATTN,
            device_map=self.device,
        ).to(self.device)
        self.model.eval()
        self.embeddings, self.keys = [], []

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
            hidden = self.model(**inputs).last_hidden_state
            lengths = inputs['attention_mask'].sum(dim=1) - 1
            embeddings = hidden[torch.arange(hidden.size(0), device=hidden.device), lengths]  # the last token
            return torch.nn.functional.normalize(embeddings.float(), p=2, dim=1).cpu().numpy()

    def get(self, snippets: list[str]) -> np.ndarray:
        batches = []
        for i in range(0, len(snippets), self.batch_size):
            batches.append(self.encode_batch(snippets[i: i + self.batch_size]))
        return np.vstack(batches)

    def set_embeddings(self, snippets: dict[int, str]):
        self.embeddings = self.get(list(snippets.values()))
        self.keys = list(snippets.keys())

    def run(self, snippets: list[str]):
        similarities = self.embeddings @ self.get(snippets).T
        best = similarities.max(axis=1)
        closest = similarities.argmax(axis=1)
        top = set(np.argsort(-best)[:self.top].tolist())

        for i, key in enumerate(self.keys):
            if best[i] > self.similarity or i in top:
                yield {
                    'similarity': float(best[i]),
                    'snippet': snippets[closest[i]],
                    'key': key,
                }


def get_candidates(example):
    generated = [s['vulnerable_snippet'] for s in example.get('snippets', []) if not s.get('error')]

    dst = []
    # each list gets its own top: one shared top finds fewer
    for queries in [generated, get_snippets(example, 'before')]:
        if queries:
            dst.extend(embedder.run(queries))
    return dst


embedder = SnippetEmbedder()


@print_module
def run_all(language):
    examples = load_examples(f'{DATA_DIR}/res/{language}/related')
    src = {q['id']: q for q in load_examples(f'{DATA_DIR}/res/{language}/snippets')}

    with open(f'{DATA_DIR}/res/{language}/snippets/results.csv', 'w') as f:
        for q in tqdm(examples):
            related = []
            for r in get_related(q):
                if r['id'] in src and is_selected(src[r['id']]):
                    related.append(src[r['id']])
            if not related:
                continue

            for state in ['before', 'after']:
                embedder.set_embeddings(load_snippets(q['project'], q[state]['commit']))

                for r in related:
                    for c in get_candidates(r):
                        f.write(','.join(map(str, (
                            r['id'], q['id'], q['project'], q[state]['commit'], state, c['key'], c['similarity']
                        ))) + '\n')


@print_time
def run_one(example, snippets):
    if not snippets:
        return []

    embedder.set_embeddings(snippets)
    candidates = get_candidates(example)
    print('snippet candidates:', len(candidates))
    return [c['key'] for c in candidates]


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
