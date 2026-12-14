import asyncio
import aiohttp
import random
from tqdm import tqdm

from prompt.question import get_prompt, parse, PROMPT
from tools.const import print_module, is_selected, MAX_CANDIDATES_COUNT, DATA_DIR, print_time
from tools.const import API_URL, API_KEY, MODEL, VERIFY_SSL
from tools.utils import save_example, load_examples, load_snippets, get_related, mkdir

MAX_TOKENS = 4096
TIMEOUT = 600

NUM_REQUESTS = 20
MIN_CONFIDENCE = 5
MIN_SCORE = 0.5


class ConfigError(RuntimeError):
    """The API is not configured. Unlike a failed request it is never an empty answer."""


async def send_request(session, prompt, i, semaphore, max_retries=5):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": MAX_TOKENS,
        "temperature": 0.1,
    }
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    # Оборачиваем логику запроса в семафор
    async with semaphore:
        for attempt in range(max_retries):
            try:
                async with session.post(
                        f"{API_URL.rstrip('/')}/chat/completions",
                        json=payload,
                        headers=headers,
                        ssl=VERIFY_SSL
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        usage = data.get('usage') or {}
                        return i, data['choices'][0]['message']['content'], usage

                    elif response.status == 429:
                        # Пытаемся получить время ожидания из заголовка
                        retry_after = response.headers.get('Retry-After')
                        if retry_after:
                            try:
                                wait_time = float(retry_after)
                            except ValueError:
                                # Если дата, парсим иначе (упрощенно ставим дефолт)
                                wait_time = 5
                        else:
                            wait_time = 1 << attempt

                        wait_time = min(wait_time, 30) + random.uniform(0, 1)

                        print(f"Запрос {i}: лимит исчерпан. Ждем {wait_time:.2f} сек...")
                        await asyncio.sleep(wait_time)
                        continue  # Пробуем снова

                    else:
                        print(f"Ошибка запроса {i}: статус {response.status}")
                        return i, '', {}

            except Exception as e:
                print(f"Исключение при запросе {i}: {e}")
                # Задержка перед повтором при сетевых ошибках
                await asyncio.sleep((1 << attempt) + 2 * random.uniform(0, 1))

        return i, '', {}  # Возвращаем пустоту, если все попытки исчерпаны


async def get(prompts):
    if not prompts:
        return []
    if not API_URL:
        raise ConfigError('no LLM API URL: set API_URL in tools/const.py')

    # Увеличиваем лимит коннектора, так как контроль теперь идет через семафор
    # Это предотвращает блокировку на уровне сокетов до того, как сработает логика семафора
    connector = aiohttp.TCPConnector(limit=NUM_REQUESTS, ssl=VERIFY_SSL)
    semaphore = asyncio.Semaphore(NUM_REQUESTS)
    timeout = aiohttp.ClientTimeout(total=TIMEOUT)

    # No base_url: every request already gets a full URL, and a base_url with a path
    # but no trailing slash (e.g. https://host/v1) is rejected by aiohttp.
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        tasks = [send_request(session, prompt, k, semaphore) for k, prompt in enumerate(prompts)]
        results = await asyncio.gather(*tasks)
        return results


def get_candidates(q, snippets):
    keys = list(snippets.keys())
    snippets = list(snippets.values())

    prompts = [get_prompt(q, s) for s in snippets]
    dst = [{'key': k, 'snippet': s} for k, s in zip(keys, snippets)]

    # Запускаем асинхронный цикл и обрабатываем результаты
    gathered_results = asyncio.run(get(prompts))
    usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}

    for i, result, item_usage in gathered_results:
        for name in usage:
            usage[name] += item_usage.get(name) or 0

        parsed = parse(result)
        if parsed['confidence'] > MIN_CONFIDENCE and parsed['score'] > MIN_SCORE:
            dst[i].update(parsed)

    if not usage['total_tokens']:
        usage['total_tokens'] = usage['prompt_tokens'] + usage['completion_tokens']

    return [c for c in dst if 'score' in c], usage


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

                    candidates, _ = get_candidates(dst, snippets)
                    candidates.sort(key=lambda d: -d['confidence'])

                    candidates = [c for c in candidates if c['score'] > 0.5]

                    q['results'].append({
                        'id': r['id'],
                        'state': state,
                        'method': 'api_question',
                        'model': MODEL,
                        'prompt': PROMPT,
                        'candidates': candidates[:MAX_CANDIDATES_COUNT]
                    })
            except ConfigError:
                raise
            except Exception as e:
                print(e)
                pass

        save_example(dst_dir, q)

@print_time
def run_one(example, snippets):
    try:
        candidates, usage = get_candidates(example, snippets)
        print(usage)
        print('api question candidates:', len(candidates))
        return candidates

    except ConfigError:
        raise
    except Exception as e:
        print(e)
        return []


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
