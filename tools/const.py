import os
import time

from dotenv import load_dotenv
from collections import Counter
from functools import wraps

load_dotenv()

MAX_FILES_COUNT = 200
MAX_CANDIDATES_COUNT = 10

VERIFY_SSL = False
API_URL = 'https://llm-proxy.t-tech.team/v1'
API_KEY = os.getenv('TGPT_API_KEY')
MODEL = 'tgpt/text.reasoning.sota'
DATA_DIR = '/data'
LLM_PROVIDER = 'tgpt'
EMBED_DIR = '/embed'
EMBED_ATTN = 'eager'
EMBED_DTYPE = 'bfloat16'
EMBED_BATCH_SIZE = 32

# VERIFY_SSL = True
# API_URL = 'https://openrouter.ai/api/v1'
# API_KEY = os.getenv('OPENROUTER_API_KEY')
# MODEL = 'anthropic/claude-haiku-5.5'
# DATA_DIR = '/Users/gleb/data'
# LLM_PROVIDER = 'openrouter'
# EMBED_DIR = '/Users/gleb/data/embed'
# EMBED_ATTN = 'sdpa'
# EMBED_DTYPE = 'float16'
# EMBED_BATCH_SIZE = 8

# Updates whose before and after files are both test code are not sent to the LLM in analyze.fixed.
SKIP_TEST_UPDATES = True

# YEARS = list(map(str, range(2018, 2027)))
YEARS = list(map(str, range(2024, 2027)))
SEVERITIES = ['medium', 'high', 'critical']

DST_DIR = '../dst'
SRC_DIR = '../src'

TOP_CWES = {
    "CWE-20", "CWE-22", "CWE-78", "CWE-79", "CWE-89", "CWE-94", "CWE-95", "CWE-200", "CWE-269", "CWE-285", "CWE-287", "CWE-295", "CWE-306", "CWE-321", "CWE-352", "CWE-400",
    "CWE-409", "CWE-434", "CWE-502", "CWE-532", "CWE-601", "CWE-611", "CWE-639", "CWE-770", "CWE-787", "CWE-798", "CWE-862", "CWE-863", "CWE-918", "CWE-1333", "CWE-1336"
}

GROUP_CWES = {
    'A (доступ и авторизация)': ['CWE-862', 'CWE-863', 'CWE-285', 'CWE-287', 'CWE-306', 'CWE-284', 'CWE-269', 'CWE-639'],
    'B (инъекция и исполнение)': ['CWE-94', 'CWE-95', 'CWE-917', 'CWE-77', 'CWE-78', 'CWE-89', 'CWE-1336', 'CWE-1333'],
    'B1 (вывод в разметка)': ['CWE-79', 'CWE-80', 'CWE-116'],
    'C (разбор недоверенных данных)': ['CWE-502', 'CWE-611', 'CWE-444'],
    'C1 (путь и загрузка файлов)': ['CWE-22', 'CWE-36', 'CWE-73', 'CWE-434'],
    'C2 (запросы вовне)': ['CWE-918', 'CWE-601', 'CWE-352'],
    'D (секреты и криптография)': ['CWE-798', 'CWE-522', 'CWE-295', 'CWE-532', 'CWE-200', 'CWE-327', 'CWE-347'],
    'E (ресурсы и время)': ['CWE-400', 'CWE-770', 'CWE-835', 'CWE-362', 'CWE-409'],
    'F (память и протокол)': ['CWE-787', 'CWE-915'],
    'G (зонтики)': ['CWE-20', 'CWE-74', 'CWE-693', 'CWE-668']
}


def get_cwe_group():
    dst = {}
    for g, cwe_ids in GROUP_CWES.items():
        for cwe_id in cwe_ids:
            dst[cwe_id] = g
    return dst


CWE_GROUP = get_cwe_group()

def get_cwes():
    return set(CWE_GROUP.keys()) | TOP_CWES

# CWES = get_cwes()
CWES = {'CWE-22'}

CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USAGE = Counter()


def is_selected(q: dict) -> bool:
    return any(cwe_id in CWES for cwe_id in q['cwe_ids'])


def print_module(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        print(f.__module__)
        return f(*args, **kwargs)

    return wrapper

def print_time(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        o = time.perf_counter()
        res = f(*args, **kwargs)
        print(f'{f.__module__}.{f.__name__}: {time.perf_counter() - o:.3f}s')
        return res

    return wrapper
