import json
import os
import shutil
import stat
import subprocess
import time
import re

from prepare.utils import get_is_code
from tools.const import DATA_DIR


def parse_json(response: str) -> dict | None:
    """
    Находит первый полный JSON-объект (в {}) в тексте и парсит его.
    Подходит, если JSON встроен в прозу.
    """
    # Находим открывающую скобку
    start = response.find("{")
    if start == -1:
        return None

    # Счётчик скобок для поиска сбалансированной пары
    count = 0
    for i in range(start, len(response)):
        if response[i] == "{":
            count += 1
        elif response[i] == "}":
            count -= 1
            if count == 0:
                end = i + 1
                break
    else:
        return None

    try:
        return json.loads(response[start:end])
    except json.JSONDecodeError:
        return None


def onerror(func, path, exc_info):
    if not os.access(path, os.W_OK):
        os.chmod(path, stat.S_IWUSR)
        func(path)
    else:
        raise


def cpfile(src, dst, folder, file):
    a = os.path.join(folder, file)
    f = dst + folder.removeprefix(src)
    mkdir(f)
    b = os.path.join(f, file)
    shutil.copy(a, b)


def rmdir(path: str) -> None:
    if os.path.exists(path):
        shutil.rmtree(path, onerror=onerror)
    if os.path.exists(path):
        subprocess.run(['rm', '-rf', path], check=True)


def get_device():
    import torch

    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def mkdir(path: str, force=True) -> None:
    if force:
        rmdir(path)
    os.makedirs(path, exist_ok=True)


def get_packages(path):
    packages = set()
    pattern = re.compile(r'^\s*package\s+([\w.]+);', re.MULTILINE)

    for root, dirs, files in os.walk(path):
        for file in files:
            if file.endswith('.java'):
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, encoding='utf-8') as f:
                        content = f.read()
                        m = pattern.search(content)
                        if m:
                            packages.add(m[1])
                except (IOError, UnicodeDecodeError) as e:
                    print(f"Ошибка при чтении файла {file_path}: {e}")

    return packages


BUILD_JAVA_FILES = {'pom.xml', 'build.sbt', 'BUILD', 'ivy.xml', 'build.xml', 'build.gradle', 'build.gradle.kts'}
BUILD_PYTHON_FILES = {'pyproject.toml', 'setup.py', 'setup.cfg'}

BUILD_FILES = BUILD_JAVA_FILES | BUILD_PYTHON_FILES


def get_paths(src, language):
    if language == 'java':
        return get_java_paths(src)
    if language == 'python':
        return get_python_paths(src)
    raise NotImplementedError


def get_java_paths(src):
    dst = {'': []}

    for root, dirs, files in os.walk(src):
        prefix = root = root.removeprefix(src).removeprefix('/')

        if BUILD_JAVA_FILES.intersection(files) or root.endswith('src/main/java') or root.endswith('src/test/java'):
            dst[root] = []
        elif root.endswith('src/main') or root.endswith('src/test'):
            if 'java' in dirs:
                dst[root] = []
        elif root.endswith('examples'):
            dst[root] = []

        if root not in dst:
            roots = [r for r in dst if root.startswith(r)]
            if not roots:
                continue
            root = max(roots)

        for file in files:
            if file.endswith('.java'):
                dst[root].append(f'{prefix}/{file}'.removeprefix('/'))

    print('roots:', len(dst))
    return {root: paths for root, paths in dst.items() if paths}


def get_python_paths(src):
    build_files = {'pyproject.toml', 'setup.py', 'setup.cfg'}
    ignored_dirs = {
        '.git', '.hg', '.svn',
        '__pycache__',
        '.venv', 'venv', 'env',
        '.tox', '.nox',
        'build', 'dist',
    }

    dst = {'': []}

    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in ignored_dirs]

        prefix = root = root.removeprefix(src).removeprefix('/')

        if (
                build_files.intersection(files)
                or root in ('src', 'tests', 'test', 'examples')
                or any(root.endswith(f'/{d}') for d in ('src', 'tests', 'test', 'examples'))
        ):
            dst[root] = []

        if root not in dst:
            # '' is the project root: it is an ancestor of every directory
            # ('x'.startswith('/') is False, so it needs an explicit check).
            roots = [r for r in dst if not r or root == r or root.startswith(f'{r}/')]
            root = max(roots, key=len)

        for file in files:
            if file.endswith('.py'):
                dst[root].append(f'{prefix}/{file}'.removeprefix('/'))

    print('roots:', len(dst))
    return {root: paths for root, paths in dst.items() if paths}


TEST_DIR = re.compile(r'(^|/)tests?(/|$)', re.IGNORECASE)
MAVEN_TEST_DIR = re.compile(r'(^|/)src/test(/|$)')
MAVEN_MAIN_DIR = re.compile(r'(^|/)src/main(/|$)')
PYTHON_TEST_FILE = re.compile(r'(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$')


def is_test_path(path: str) -> bool:
    """Whether a repository-relative path is test code.

    A directory named test/tests marks tests, except under src/main, where it
    is an ordinary package (e.g. hudson/tasks/test/TestResult.java in
    jenkinsci/junit-plugin). File names are only used for Python's pytest
    convention: in Java, names like TestResult.java are production classes."""
    if MAVEN_TEST_DIR.search(path):
        return True
    if MAVEN_MAIN_DIR.search(path):
        return False
    return bool(TEST_DIR.search(path)) or bool(PYTHON_TEST_FILE.search(path))


def is_test_update(before: dict, after: dict) -> bool:
    """True if both the before and the after function live in test code."""
    return is_test_path(before.get('path', '')) and is_test_path(after.get('path', ''))


def get_fix_commits(states: list[dict]) -> list[dict]:
    """The advisory's fix commits among the states, if they change code: a fix commit's ancestor is its parent,
    a release diff's is the last vulnerable release."""
    return [s for s in states if s['ancestor']['commit'] == s.get('parent') and s.get('changes')]


def copy_files(src, dst, language) -> int:
    is_code = get_is_code(language)
    count = 0

    for folder, dirs, files in os.walk(src):
        for file in files:
            if is_code(file) or file in BUILD_FILES:
                a = os.path.join(folder, file)
                f = dst + folder.removeprefix(src)
                os.makedirs(f, exist_ok=True)
                b = os.path.join(f, file)
                shutil.copy(a, b)

                count += is_code(file)
    return count


def read_cwes():
    cwes = {}
    with open("data/cwes.jsonl", encoding="utf-8") as src:
        for q in src:
            cwe = json.loads(q)
            cwes[cwe["id"]] = cwe
    return cwes


def read_cves():
    cves = {}
    with open("data/cves.jsonl", encoding="utf-8") as src:
        for q in src:
            cve = json.loads(q)
            cves[cve["id"]] = cve
    return cves


def get_cwe_cve_ids(cves):
    dst = []
    for cve in cves.values():
        for cwe_id in cve.get('cwe_ids', []):
            dst.append((cwe_id, cve['id'], cve['language']))
    return set(dst)


def safe(tries=3, sleep=30):
    def decorator(func):
        def wrapper(*args, **kwargs):
            for i in range(tries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    print(f"{i}. {func.__name__}: {e}")
                    time.sleep(sleep)
            return None

        return wrapper

    return decorator


def rm_comments(code: str) -> str:
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.DOTALL)
    return re.sub(r"//.*", " ", code)


def rm_spaces(code: str) -> str:
    return re.sub(r'\s', '', code.lower())


def get_hash(code: str) -> str:
    return rm_spaces(rm_comments(code))


def load_examples(work_dir):
    dst = []

    for f in sorted(os.listdir(work_dir)):
        if f.endswith('.json'):
            with open(f"{work_dir}/{f}") as src:
                dst.append(json.load(src))
    return dst


def example_exists(dst_dir, q):
    return os.path.exists(f'{dst_dir}/{q["id"]}.json')


def save_example(dst_dir, q):
    with open(f'{dst_dir}/{q["id"]}.json', 'w', encoding='utf-8') as dst:
        json.dump(q, dst, ensure_ascii=False)


def get_counts(project: str, commit: str) -> int:
    dst_dir = f'{DATA_DIR}/git/dst/{project}/{commit}'
    return len(os.listdir(dst_dir)) if os.path.exists(dst_dir) else 0


def state_exists(project: str, commit: str) -> bool:
    return os.path.exists(f'{DATA_DIR}/git/src/{project}/{commit}')


def read_snippets(project: str, commit: str, key="snippet") -> list[dict]:
    dst_dir = f'{DATA_DIR}/git/dst/{project}/{commit}'
    dst = []
    for id in os.listdir(dst_dir):
        if '.' in id:
            continue
        with open(f'{dst_dir}/{id}/{key}.txt') as src:
            dst.append(src.read())

    return dst


def load_snippets(project: str, commit: str) -> dict[int, str]:
    src = f'{DATA_DIR}/git/dst/{project}/{commit}'

    dst = {}
    for id in os.listdir(src):
        if '.' in id:
            continue
        with open(f'{src}/{id}/context.txt') as f:
            dst[int(id)] = f.read()

    # print('contexts:', len(dst))
    return dst


def get_snippets(q, state):
    dst = []
    for u in q['updates']:
        if u.get('fixed'):
            dst.append(u[state]['snippet'])
    return dst


def get_related(q, max_count=3, min_similarity=7):
    q['related'].sort(key=lambda d: (d['similarity'], d['confidence']), reverse=True)
    return [r for r in q['related'] if not r.get('error') and r['similarity'] >= min_similarity][:max_count]
