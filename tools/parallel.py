import os
from concurrent.futures import ThreadPoolExecutor

from tqdm import tqdm

DEFAULT_WORKERS = 8


def get_workers() -> int:
    """LLM_WORKERS=1 restores strictly sequential calls."""
    try:
        return max(1, int(os.getenv('LLM_WORKERS', DEFAULT_WORKERS)))
    except ValueError:
        return DEFAULT_WORKERS


def pmap(func, items, workers: int | None = None, desc: str | None = None) -> list:
    """[func(x) for x in items] on a thread pool (the work is I/O bound), in input order.
    If a worker raises, the calls not started yet are cancelled and the error propagates."""
    items = list(items)
    with ThreadPoolExecutor(max(1, min(get_workers() if workers is None else workers, len(items)))) as pool:
        return list(tqdm(pool.map(func, items), total=len(items), desc=desc, disable=desc is None))
