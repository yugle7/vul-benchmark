import hashlib
import json
import os
import tempfile

from tools.const import DATA_DIR

# Bump to invalidate every cached response (e.g. if the stored format changes).
CACHE_VERSION = '1'


def cache_key(*parts: str) -> str:
    """Stable key for a request. Parts are length-prefixed so that
    ('ab', 'c') and ('a', 'bc') never collide."""
    h = hashlib.sha256()
    for part in (CACHE_VERSION, *parts):
        data = part.encode('utf-8')
        h.update(f'{len(data)}:'.encode())
        h.update(data)
    return h.hexdigest()


class DiskCache:
    """Content-addressed store of parsed LLM responses, one JSON file per key.

    Best effort by design: it only ever saves money, so a read or write failure
    (missing directory permissions, a file truncated by a crash) behaves like a
    miss and never loses a response that was already paid for.
    """

    def __init__(self, root: str):
        self.root = root
        self._warned = False

    @classmethod
    def from_env(cls) -> 'DiskCache | None':
        if os.getenv('LLM_CACHE', '1').strip().lower() in ('0', 'false', 'no', 'off'):
            return None
        return cls(os.getenv('LLM_CACHE_DIR') or f'{DATA_DIR}/cache/llm')

    def to_path(self, key: str) -> str:
        return os.path.join(self.root, key[:2], f'{key}.json')

    def get(self, key: str) -> dict | None:
        try:
            with open(self.to_path(key), encoding='utf-8') as f:
                value = json.load(f)
        except (OSError, ValueError):
            return None
        return value if isinstance(value, dict) and value else None

    def put(self, key: str, value: dict) -> None:
        path = self.to_path(key)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix='.tmp')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(value, f, ensure_ascii=False)
                os.replace(tmp, path)  # atomic: readers never see a partial file
            except BaseException:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise
        except OSError as e:
            if not self._warned:
                self._warned = True
                print(f'llm cache disabled for writes ({self.root}): {e}')
