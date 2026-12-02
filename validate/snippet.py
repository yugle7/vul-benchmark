from __future__ import annotations

from tqdm import tqdm

from apply.snippet import normalize_embeddings
from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, save_example, get_snippets, read_snippets, state_exists

MAX_SNIPPETS_COUNT = 100


class Client:
    file_paths: list[str] = []
    model_name: str = "claudios/unixcoder-base"

    dimension: int = 768
    batch_size: int = 32

    similarity = 0.75

    embeddings = []
    snippets = []

    def __init__(self):
        from transformers import AutoModel, AutoTokenizer

        self.model = AutoModel.from_pretrained(self.model_name)
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model.eval()

    def set_embeddings(self, snippets: list[dict]):
        self.embeddings = self.get_embeddings(snippets)

    def get_embeddings(self, snippets: list[str]):
        if len(snippets) < 2 * self.batch_size:
            return normalize_embeddings(self.encode_batch(snippets))

        import numpy as np

        embeddings = []

        for i in range(0, len(snippets), self.batch_size):
            batch = snippets[i: i + self.batch_size]
            embeddings.append(self.encode_batch(batch))

        embeddings = np.vstack(embeddings)
        return normalize_embeddings(embeddings)

    def encode_batch(self, snippets: list[str]):
        import torch

        inputs = self.tokenizer(
            snippets, return_tensors="pt", truncation=True, padding=True, max_length=512
        )
        with torch.no_grad():
            outputs = self.model(**inputs)
            return outputs.last_hidden_state.mean(dim=1).numpy()

    def get(self, snippets: list[dict]):
        import numpy as np

        embeddings = self.get_embeddings(snippets)

        similarities = embeddings @ self.embeddings.T
        return enumerate(np.sum(similarities > self.similarity, axis=1))

    def before(self, q: dict):
        snippets = get_snippets(q, 'before')
        if len(snippets) < 10:
            return

        self.set_embeddings(snippets)
        for i, n in self.get([s['vulnerable_snippet'] for s in q['snippets']]):
            if n == 0:
                q['snippets'][i]['error'] = 'before'

    def after(self, q: dict):
        snippets = get_snippets(q, 'after')
        if not snippets:
            return

        self.set_embeddings(snippets)
        for i, n in self.get([s['vulnerable_snippet'] for s in q['snippets']]):
            if n:
                q['snippets'][i]['error'] = 'after'

    def validate(self, q: dict, snippets: list[str]):
        self.set_embeddings(snippets[:MAX_SNIPPETS_COUNT])
        for i, n in self.get([s['vulnerable_snippet'] for s in q['snippets']]):
            if n > max(4, len(snippets) // 100):
                q['snippets'][i]['error'] = 'common'


@print_module
def run_all(language):
    dst_dir = f'{DATA_DIR}/res/{language}/snippets'
    examples = load_examples(dst_dir)
    client = Client()

    for q in tqdm(examples):
        if not q['snippets']:
            continue

        project = q['project']
        commit = q['after']['commit']

        if not state_exists(project, commit):
            continue

        client.before(q)
        client.after(q)

        if all(s.get('error') for s in q['snippets']):
            print(project)
            continue

        snippets = read_snippets(project, commit)
        client.validate(q, snippets)

        save_example(dst_dir, q)


client = None


def get_client():
    global client
    if client is None:
        client = Client()
    return client


def run_one(example):
    if not example['snippets']:
        return example

    project = example['project']
    commit = example['after']['commit']
    if not state_exists(project, commit):
        return example

    validator = get_client()
    validator.before(example)
    validator.after(example)

    if all(snippet.get('error') for snippet in example['snippets']):
        return example

    validator.validate(example, read_snippets(project, commit))
    return example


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
