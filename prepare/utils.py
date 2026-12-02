import json

from tools.java_extract import Extractor as JavaExtractor
from tools.python_extract import Extractor as PythonExtractor


def read_examples(work_dir):
    with open(f"{work_dir}/examples.jsonl", encoding="utf-8") as src:
        dst = [json.loads(q) for q in src]

    print('examples:', len(dst))
    return dst


def write_examples(examples, work_dir):
    print('examples:', len(examples))

    with open(f'{work_dir}/examples.jsonl', 'w', encoding='utf-8') as dst:
        for q in examples:
            dst.write(json.dumps(q, ensure_ascii=False) + '\n')


def get_is_code(language):
    if language == 'java':
        return lambda q: q.endswith('.java')
    elif language == 'python':
        return lambda q: q.endswith('.py')
    raise NotImplementedError


def get_extractor(language):
    if language == 'java':
        return JavaExtractor()
    if language == 'python':
        return PythonExtractor()
    raise NotImplementedError
