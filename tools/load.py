import base64
import difflib

import subprocess
from datetime import datetime, timedelta
from functools import cache

from prepare.utils import get_is_code
from .utils import mkdir, safe
import os

import requests

from dotenv import load_dotenv

load_dotenv()

API = 'https://api.github.com'


def get_headers(token):
    return {
        'Authorization': f'token {token}',
        "X-GitHub-Api-Version": "2026-03-10",
        'Accept': 'application/vnd.github.v3+json'
    }


def get_preview_headers(token):
    return {
        'Authorization': f'token {token}',
        "X-GitHub-Api-Version": "2026-03-10",
        'Accept': 'application/vnd.github.groot-preview+json'
    }


headers = get_headers(os.getenv("GITHUB_TOKEN"))
preview_headers = get_preview_headers(os.getenv("GITHUB_TOKEN"))


@safe()
def github_get(url, **params):
    r = requests.get(f'{API}/{url}', headers=headers, params=params)
    r.raise_for_status()
    return r.json()


def is_specific(project, description):
    owner, repo = project.lower().split('/')
    description = description.lower()
    return owner in description or repo in description


@safe()
def get_count(project, language):
    is_code = get_is_code(language)

    def count(url):
        n = 0
        for q in requests.get(url, headers=headers).json():
            if q['type'] == 'file' and is_code(q['name']):
                n += 1
            elif q['type'] == 'dir':
                n += count(q['url'])
        return n

    return count(f'{API}/repos/{project}/contents')


def get_files_count(src, language):
    is_code = get_is_code(language)
    count = 0
    for root, dirs, files in os.walk(src):
        count += sum(is_code(f) for f in files)
    print('get_files_count:', count)
    return count


def get_lines_count(src, language) -> int:
    is_code = get_is_code(language)
    count = 0
    for folder, dirs, files in os.walk(src):
        for file in files:
            if is_code(file):
                try:
                    with open(folder + '/' + file, encoding='utf-8') as f:
                        for line in f:
                            q = line.strip()
                            if q and q[0] not in "*/#":
                                count += 1
                except Exception as e:
                    print(e)
    print('get_lines_count:', count)
    return count


@safe()
def get_content(project: str, commit: str, path: str):
    raw_url = f"https://raw.githubusercontent.com/{project}/{commit}/{path}"

    try:
        res = requests.get(raw_url, timeout=30, headers=headers)
        res.raise_for_status()
        return res.text

    except requests.exceptions.RequestException as e:
        raise Exception(f"Ошибка загрузки: {e}")


@safe()
def load_commit(project: str, commit: str):
    url = f"{API}/repos/{project}/commits/{commit}?diff=1"
    response = requests.get(url, headers=headers)

    if response.status_code != 200:
        raise Exception(f"Ошибка получения коммита {commit}: {response.status_code}")

    return response.json()


def get_previous_commit(project: str, commit: str) -> str | None:
    """
    Возвращает хэш предыдущего коммита для указанного коммита.

    Args:
        project: GitHub путь репозитория в формате owner/repo
        commit: Хэш коммита

    Returns:
        Хэш предыдущего коммита или None, если коммит является первым в истории

    Raises:
        Exception: При ошибке запроса к GitHub API
    """
    data = load_commit(project, commit)
    if not data:
        return None

    parents = data.get("parents", [])

    if not parents:
        return None

    return parents[0]["sha"]


def to_date(date, days=90):
    date = datetime.fromisoformat(date) + timedelta(days=days)
    return date.strftime("%Y-%m-%dT%H:%M:%SZ")


@safe()
def load_commits(q, force):
    since = q['states'][0]['date'][:10] + 'T00:00:00Z'
    until = to_date(q['states'][-1]['date'])

    dst = {}

    with requests.Session() as session:
        params = {
            "per_page": 100,
            "page": 0,
            "since": since,
            "until": until
        }
        if force:
            params['sha'] = q['states'][0]['commit']

        @safe()
        def get():
            r = session.get(
                f"{API}/repos/{q['project']}/commits",
                params=params,
                headers=headers
            )
            r.raise_for_status()
            return r.json()

        while True:
            params['page'] += 1

            data = get()
            if not data:
                break

            for c in data:
                dst[c["sha"]] = {
                    "date": c["commit"]["committer"]["date"],
                    "parents": [p["sha"] for p in c["parents"]],
                }

    for commit, data in dst.items():
        for parent in data["parents"]:
            if parent in dst:
                dst[parent]["child"] = commit

    return dst


def get_branch(project, commit):
    url = f"{API}/repos/{project}/commits/{commit}/branches-where-head"
    response = requests.get(url, headers=preview_headers)
    if response.status_code == 200:
        for branch in response.json():
            return branch
    return None


@safe(3, 60)
def is_reachable(project, commit, branch):
    url = f"https://api.github.com/repos/{project}/compare/{branch}...{commit}"
    res = requests.get(url, headers=headers)
    data = res.json()
    if res.status_code == 404:
        if data['message'].startswith('No common ancestor'):
            return False
    res.raise_for_status()
    return data.get("status") in ("identical", "ahead", "behind")


@safe(3)
def get_data(project):
    url = f"{API}/repos/{project}"

    res = requests.get(url, headers=headers)
    res.raise_for_status()
    data = res.json()

    res = requests.get(f"{url}/commits/{data['default_branch']}", headers=headers)
    res.raise_for_status()
    tree = res.json()["commit"]["tree"]["sha"]

    res = requests.get(f"{url}/git/trees/{tree}?recursive=1", headers=headers)
    res.raise_for_status()
    tree = res.json()["tree"]

    data['files'] = [node['path'] for node in tree if node["type"] == "blob"]
    return data


@cache
def get_date(project: str, commit: str) -> str:
    data = load_commit(project, commit)
    return data["commit"]["committer"]["date"] if data else None


def get_states(project: str, commits: list[str]) -> list[dict[str, str]]:
    states = []

    for commit in commits:
        data = load_commit(project, commit)
        if not data:
            continue

        date = data["commit"]["committer"]["date"]
        message = data["commit"]["message"]
        if len(commit) < 40:
            commit = data['sha']

        parents = [q['sha'] for q in data.get("parents", [])]
        parent = parents[0] if parents else None

        changes = [{
            'filename': q['filename'],
            'patch': q['patch'],
            'status': q['status']
        } for q in data['files'] if q['filename'].endswith('.java') and 'patch' in q]

        for q in changes:
            if q['status'] != 'modified':
                q.pop('patch')

        states.append({
            'date': date,
            'message': message,
            'commit': commit,
            'parent': parent,
            'changes': changes
        })

    states.sort(key=lambda q: q['date'])
    return states


def add_changes(project: str, states: list[dict], is_code):
    for s in states:
        data = github_get(f"repos/{project}/compare/{s['ancestor']['commit']}...{s['commit']}")
        if not data:
            continue

        changes = [{
            'filename': q['filename'],
            'patch': q['patch'],
            'status': q['status']
        } for q in data['files'] if is_code(q['filename']) and 'patch' in q]

        for q in changes:
            if q['status'] != 'modified':
                q.pop('patch')

        s['changes'] = changes


@safe()
def clone(project: str, dst: str) -> None:
    """An empty repository with the project as origin: checkout fetches only the commit it needs, as a full clone
    of a big repository (e.g. py-pdf/pypdf) does not fit the timeout."""
    if os.path.exists(dst):
        return True

    print('clone:', project)
    mkdir(dst)

    try:
        for args in (["init", "-q"], ["remote", "add", "origin", f"https://github.com/{project}.git"]):
            res = subprocess.run(["git", "-C", dst, *args], capture_output=True, text=True, timeout=120)
            if res.returncode != 0:
                raise Exception(f"{project}: {res.stderr}")

    except subprocess.TimeoutExpired:
        print("Превышен таймаут при клонировании репозитория")
        return False

    except Exception as e:
        raise Exception(f"Ошибка при клонировании: {e}")

    return True


subprocess.run(["git", "config", "--global", "http.postBuffer", "524288000"])


@safe()
def checkout(src: str, commit: str) -> None:
    print('checkout:', commit)

    try:
        for args in (["fetch", "-q", "--depth", "1", "origin", commit], ["checkout", "-q", "FETCH_HEAD"]):
            res = subprocess.run(["git", "-C", src, *args], capture_output=True, text=True, timeout=600)
            if res.returncode != 0:
                raise Exception(f"{commit}: {res.stderr}")

    except subprocess.TimeoutExpired:
        print("Превышен таймаут при чекауте")
        return False

    except Exception as e:
        raise Exception(f"Ошибка при чекауте: {e}")

    return True


@safe()
def get_commit(project):
    url = f'{API}/repos/{project}/commits'

    params = {'per_page': 1}

    response = requests.get(url, params=params, headers=headers)
    response.raise_for_status()

    data = response.json()[0]
    return data["sha"]


@cache
def get_tag_commit(project):
    dst = []
    page = 1

    while True:
        data = github_get(f"repos/{project}/tags", per_page=100, page=page)

        if not data:
            break

        dst.extend((tag["name"], tag["commit"]["sha"]) for tag in data)
        page += 1

    return {name: commit for name, commit in dst}


def get_tree(project: str, commit: str, token=None):
    return github_get(f"repos/{project}/git/trees/{commit}", recursive=1)


@cache
def get_blob(project: str, sha: str):
    data = github_get(f"{API}/repos/{project}/git/blobs/{sha}")
    return base64.b64decode(data["content"]).decode("utf-8")


def compare_trees(project: str, parent: str, commit: str):
    before_tree = get_tree(project, parent)
    after_tree = get_tree(project, commit)

    before_files = {
        t["path"]: t["sha"] for t in before_tree["tree"] if t["type"] == "blob" and t["path"].endswith(".java")
    }

    after_files = {
        t["path"]: t["sha"] for t in after_tree["tree"] if t["type"] == "blob" and t["path"].endswith(".java")
    }

    changes = []

    for path in before_files.keys() | after_files.keys():
        before_sha = before_files.get(path)
        after_sha = after_files.get(path)

        if before_sha == after_sha:
            continue

        if before_sha is None:
            status = "added"
            before_text = ""
            after_text = get_blob(project, after_sha)
        elif after_sha is None:
            status = "deleted"
            before_text = get_blob(project, before_sha)
            after_text = ""
        else:
            status = "modified"
            before_text = get_blob(project, before_sha)
            after_text = get_blob(project, after_sha)

        patch = "".join(difflib.unified_diff(
            before_text.splitlines(keepends=True),
            after_text.splitlines(keepends=True),
            fromfile=path,
            tofile=path,
        ))

        changes.append({
            "filename": path,
            "patch": patch,
            "status": status,
        })

    return changes
