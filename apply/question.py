import asyncio
from collections import defaultdict

import aiohttp
from tqdm import tqdm

from prompt.question import get_prompt, parse
from vllm_server import HOST, PORT, MODEL_PATH
from tools.const import print_module, DATA_DIR
from tools.utils import load_examples, load_snippets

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
METHODS = ['ast_patterns', 'str_patterns', 'snippets', 'rules/tbank', 'rules/community']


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
    src = {q['id']: q for q in load_examples(src_dir)}

    candidates = defaultdict(lambda: defaultdict(set))
    for method in METHODS:
        with open(f'{DATA_DIR}/res/{language}/{method}/results.csv') as f:
            for line in f:
                r, q, project, commit, state, key, confidence = line.strip().split(',')
                if float(confidence) > 0:
                    k = (r, q, project, commit, state)
                    key = int(key)
                    confidence = float(confidence)
                    c = candidates.get(k)
                    if not c:
                        candidates[k] = {key: confidence}
                    elif key in c:
                        if c[key] < confidence:
                            c[key] = confidence
                    else:
                        c[key] = confidence

    with open(f'{src_dir}/results.csv', 'w') as f:
        for (r, q, project, commit, state), confidences in tqdm(candidates.items()):
            snippets = load_snippets(project, commit)
            for c in get_candidates(src[r], {key: snippets[key] for key in confidences})[0]:
                key = c['key']
                f.write(','.join(map(str, (
                    r, q, project, commit, state, key, confidences[key], c['confidence']
                ))) + '\n')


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
