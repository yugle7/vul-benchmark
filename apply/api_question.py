import asyncio
import aiohttp
import random
from tqdm import tqdm

from prompt.question import get_prompt, parse, PROMPT
from tools.const import print_module, is_selected, MAX_CANDIDATES_COUNT, LLM_PROXY_API_KEY, DATA_DIR
from tools.utils import save_example, load_examples, load_snippets, get_related, mkdir

LLM_PROXY_URL = "https://llm-proxy.t-tech.team/v1/chat/completions"

MODEL = "tgpt/qwen36-35b-a3b-fp8"
# MODEL = "tgpt/text.agent.light"


NUM_REQUESTS = 20


async def send_request(session, prompt, i, semaphore, max_retries=5):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 128,
        "temperature": 0.1
    }
    headers = {
        "Authorization": f"Bearer {LLM_PROXY_API_KEY}",
        "Content-Type": "application/json"
    }

    # Оборачиваем логику запроса в семафор
    async with semaphore:
        for attempt in range(max_retries):
            try:
                async with session.post(LLM_PROXY_URL, json=payload, headers=headers, ssl=False) as response:
                    if response.status == 200:
                        data = await response.json()
                        return i, data['choices'][0]['message']['content']

                    elif response.status == 429:
                        # Пытаемся получить время ожидания из заголовка
                        retry_after = response.headers.get('Retry-After')
                        if retry_after:
                            try:
                                wait_time = float(retry_after)
                            except ValueError:
                                # Если дата, парсим иначе (упрощенно ставим дефолт)
                                wait_time = 5.0
                        else:
                            wait_time = 1 << attempt

                        wait_time = min(wait_time, 30.0) + random.uniform(0, 1)

                        print(f"Запрос {i}: лимит исчерпан. Ждем {wait_time:.2f} сек...")
                        await asyncio.sleep(wait_time)
                        continue  # Пробуем снова

                    else:
                        print(f"Ошибка запроса {i}: статус {response.status}")
                        return i, ''

            except Exception as e:
                print(f"Исключение при запросе {i}: {e}")
                # Задержка перед повтором при сетевых ошибках
                await asyncio.sleep(1 << attempt + 2 * random.uniform(0, 1))

        return i, ''  # Возвращаем пустоту, если все попытки исчерпаны


async def get(prompts):
    # Увеличиваем лимит коннектора, так как контроль теперь идет через семафор
    # Это предотвращает блокировку на уровне сокетов до того, как сработает логика семафора
    connector = aiohttp.TCPConnector(limit=NUM_REQUESTS, ssl=False)
    semaphore = asyncio.Semaphore(NUM_REQUESTS)
    timeout = aiohttp.ClientTimeout(total=120)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        tasks = [send_request(session, prompt, k, semaphore) for k, prompt in enumerate(prompts)]
        results = await asyncio.gather(*tasks)
        return results


def get_candidates(q, snippets):
    keys = list(snippets.keys())
    snippets = list(snippets.values())

    prompts = [get_prompt(q, s) for s in snippets]
    results = [{'key': k, 'snippet': s} for k, s in zip(keys, snippets)]

    # Запускаем асинхронный цикл и обрабатываем результаты
    gathered_results = asyncio.run(get(prompts))

    for i, result in gathered_results:
        results[i].update(parse(result))

    return results


@print_module
def run_all(language: str) -> None:
    src_dir = f'{DATA_DIR}/res/{language}/related'
    dst_dir = f'{DATA_DIR}/dst/{language}/api_question'
    mkdir(dst_dir, True)

    examples = load_examples(src_dir)
    src = {q['id']: q for q in examples}

    for q in tqdm(examples):
        related = [r for r in get_related(q) if r['id'] in src]
        if not related:
            continue

        print('related:', len(related))

        for state in ['before', 'after']:
            try:
                snippets = load_snippets(q['project'], q[state]['commit'])
                print(state, 'snippets:', len(snippets))

                for r in related:
                    dst = src[r['id']]
                    if not is_selected(dst):
                        continue

                    candidates = get_candidates(dst, snippets)
                    candidates.sort(key=lambda d: -d['confidence'])

                    E = [c for c in candidates if c['error']][:MAX_CANDIDATES_COUNT]
                    V = [c for c in candidates if c['score'] == 1][:MAX_CANDIDATES_COUNT]
                    U = [c for c in candidates if c['score'] == 0.5][:MAX_CANDIDATES_COUNT]

                    q['results'].append({
                        'id': r['id'],
                        'state': state,
                        'method': 'api_question',
                        'model': MODEL,
                        'prompt': PROMPT,
                        'candidates': V + E + U
                    })
            except Exception as e:
                print(e)
                pass

        save_example(dst_dir, q)


def run_one(example, snippets):
    results = []
    try:
        candidates = get_candidates(example, snippets)
        candidates = [c for c in candidates if c['score'] > 0.5]
        candidates.sort(key=lambda d: -d['confidence'])

        results.append({
            'method': 'api_question',
            'model': MODEL,
            'prompt': PROMPT,
            'candidates': candidates
        })
    except Exception as e:
        print(e)


    return results

if __name__ == '__main__':
    import argparse

    args_parser = argparse.ArgumentParser()
    args_parser.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args_parser.parse_args()
    run_all(args.language)
