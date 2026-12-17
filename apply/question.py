import asyncio
import aiohttp
from tqdm import tqdm

from prompt.question import get_prompt, parse, PROMPT
from vllm_server import HOST, PORT, MODEL_PATH, MODEL
from tools.const import print_module, is_selected, DATA_DIR, MAX_CANDIDATES_COUNT
from tools.utils import save_example, load_examples, load_snippets, get_related, mkdir

LOCAL_VLLM_URL = f"http://{HOST}:{PORT}/v1/chat/completions"
NUM_REQUESTS = 128


async def send_request(session, prompt, i):
    payload = {
        "model": MODEL_PATH,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 2048,
        "temperature": 0.1
    }

    result = ''
    usage = {}

    try:
        async with session.post(LOCAL_VLLM_URL, json=payload) as response:
            if response.status == 200:
                data = await response.json()
                result = data['choices'][0]['message']['content']
                usage = data.get('usage') or {}
    except Exception as e:
        print(e)

    return i, result, usage


async def get(prompts):
    connector = aiohttp.TCPConnector(limit=NUM_REQUESTS)

    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [send_request(session, prompt, k) for k, prompt in enumerate(prompts)]
        return await asyncio.gather(*tasks)


MIN_CONFIDENCE = 5
MIN_SCORE = 0.5


def get_candidates(q, snippets):
    prompts = [get_prompt(q, s) for s in snippets.values()]
    keys = list(snippets.keys())
    dst = []
    usage = {'prompt_tokens': 0, 'completion_tokens': 0}

    for i, r, u in asyncio.run(get(prompts)):
        for name in usage:
            usage[name] += u.get(name) or 0

        result = parse(r)
        if result['confidence'] > MIN_CONFIDENCE and result['score'] > MIN_SCORE:
            result['key'] = keys[i]
            dst.append(result)

    return dst, usage


@print_module
def run_all(language: str) -> None:
    src_dir = f'{DATA_DIR}/res/{language}/related'

    examples = load_examples(src_dir)
    src = {q['id']: q for q in examples}

    tasks = []
    for q in tqdm(examples):
        related = [r for r in get_related(q) if r['id'] in src]
        if not related:
            continue

        for state in ['before', 'after']:
            for r in related:
                dst = src[r['id']]
                if not is_selected(dst):
                    continue

                tasks.append((r['id'], q['id'], q['project'], q[state]['commit'], state))

    candidates = {}
    for method in ['ast_patterns', 'str_patterns', 'snippets']:
        with open(f'{DATA_DIR}/res/{language}/{method}/results.csv') as f:
            for line in f:
                r, q, project, commit, state, key, confidence = line.split()
                confidence = float(confidence)
                if confidence <= 0:
                    continue

                k = (r, q, project, commit, state)
                if k not in candidates:
                    candidates[k] = {}

                c = candidates[k]
                c[key] = max(c.get(k, 0), float(confidence))

    with open(f'{DATA_DIR}/res/{language}/related/results.csv') as f:
        for k, confidences in candidates.items():
            r, q, project, commit, state = k

            snippets = load_snippets(project, commit)
            snippets = {key: snippets[key] for key in confidences}
            for c in get_candidates(src[q], snippets)[0]:
                key = c['key']
                confidence = confidences[key]
                f.write(','.join([r, q, project, commit, state, key, confidence, c['confidence']]) + '\n')


def run_one(example, snippets):
    candidates, usage = get_candidates(example, snippets)
    print(usage)
    print('question candidates:', len(candidates))
    return candidates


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
