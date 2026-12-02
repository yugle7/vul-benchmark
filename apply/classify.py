from tqdm import tqdm
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

from tools.const import is_selected, print_module, MAX_FILES_COUNT, MAX_CANDIDATES_COUNT, DATA_DIR
from tools.utils import load_examples, load_snippets, save_example, get_related, mkdir


class Client:
    def __init__(self, model):
        self.tokenizer = AutoTokenizer.from_pretrained(model)
        self.model = AutoModelForSequenceClassification.from_pretrained(model)

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)
        self.model.eval()

    def get(self, code: str) -> bool:
        inputs = self.tokenizer(
            code,
            return_tensors="pt",
            truncation=True,
            max_length=512,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = self.model(**inputs).logits
            return torch.softmax(logits, dim=-1)[0, 1].item()


MODEL = 'mangsense/codebert_java'


@print_module
def run_all(language: str, model: str = 'mangsense/codebert_java') -> None:
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/dst/{language}/classify'
    mkdir(dst_dir, True)

    examples = load_examples(src_dir)

    client = Client(model)

    for q in tqdm(examples):
        related = get_related(q)
        if not related:
            continue

        for state in ['before', 'after']:
            snippets = load_snippets(q['project'], q[state]['commit'])

            probabilities = map(client.get, snippets.values())
            candidates = []
            for (k, s), p in zip(snippets.items(), probabilities):
                if p > 0.8:
                    candidates.append({
                        'key': k,
                        'probability': p,
                        'snippet': s
                    })

            candidates.sort(key=lambda q: -q['probability'])

            q['results'].append({
                'state': state,
                'method': model,
                'candidates': candidates[:MAX_CANDIDATES_COUNT]
            })

    for q in examples:
        save_example(dst_dir, q)


def run_one(snippets):
    if not snippets:
        return []

    client = Client(MODEL)

    probabilities = map(client.get, snippets.values())
    candidates = []
    for (k, s), p in zip(snippets.items(), probabilities):
        if p > 0.8:
            candidates.append({
                'key': k,
                'probability': p
            })

    candidates.sort(key=lambda q: -q['probability'])
    return candidates


models = [
    "mangsense/codebert_java",
    "mrm8488/codebert-base-finetuned-detect-insecure-code",
    "Denash/codebert-vuln-classifier",
]

if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )
    args.add_argument(
        "--model",
        type=str,
        default="mangsense/codebert_java"
    )

    args = args.parse_args()
    run_all(args.language, args.model)
