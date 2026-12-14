import re
from functools import lru_cache

from tools.load import github_get, get_date
from tools.utils import safe
from upload.version import to_version


def get_compare_commits(project, before, after):
    commits = []
    page = 1

    date = None

    while True:
        data = github_get(f"repos/{project}/compare/{before}...{after}", per_page=100, page=page)
        if not data:
            break

        if page == 1:
            date = data['base_commit']['commit']['committer']['date']

            commits_count = data.get('total_commits')
            if commits_count >= 400:
                break

        page_commits = data.get("commits", [])
        if not page_commits:
            break

        commits.extend(page_commits)

        if len(page_commits) < 100:
            break

        page += 1

    return date, {c["sha"] for c in commits}


def get_reference_commits(project, advisory):
    """Fix commits the advisory links to, also inside a pull request; without them, its merged pull requests."""
    refs, p = advisory['references'], re.escape(project)
    commits = [m[1] for r in refs if (m := re.search(rf'github\.com/{p}/(?:pull/\d+/)?commits?/([0-9a-f]{{7,40}})', r, re.I))]
    if commits:
        return commits
    pulls = [m[1] for r in refs if (m := re.search(rf'github\.com/{p}/pull/(\d+)', r, re.I))]
    return [c for n in pulls if (c := get_merge_commit(project, n))]


@safe(tries=1, sleep=0)
def get_merge_commit(project, number):
    """The commit that merged a pull request; the API version tools.load asks for has no merge_commit_sha."""
    events = github_get(f'repos/{project}/issues/{number}/events', per_page=100)
    return next((e['commit_id'] for e in events or [] if e['event'] == 'merged'), None)


def get_project(advisory):
    url = advisory['source_code_location']
    if not url:
        return None

    m = re.search(r'https?://(?:www\.)?github\.com/([-\w]+/[-\w.]+)', url)  # repository names may have dots
    if not m and 'http' not in url:
        m = re.search(r'([-\w]+/[-\w.]+)', url)

    return m[1].removesuffix('.git') if m else print(url)


def has_patched_version(advisory):
    return any(v["first_patched_version"] for v in advisory['vulnerabilities'])


def is_ahead(project, before, after):
    data = github_get(f"repos/{project}/compare/{before}...{after}")
    return data and data.get('status') in ('ahead', 'identical')


def in_commits(project, before, after, commit):
    return is_ahead(project, commit, before) == False and is_ahead(project, commit, after) == True


@lru_cache
def load_state(project: str, commit: str):
    data = github_get(f'repos/{project}/commits/{commit}')

    return data and {
        'commit': data["sha"],
        'date': data['commit']['committer']['date'],
        'message': data['commit']['message'],
        'parent': data['parents'][0]['sha'] if data.get('parents') else None
    }

def check(version, conditions):
    ok = False

    for condition in conditions.split(","):
        condition = condition.strip()

        m = re.search(r"(>=|<=|>|<|=)", condition)
        if not m:
            continue

        v = to_version(condition)
        if not v:
            continue

        ok = True

        op = m[1] or "="
        if op == ">=" and not version >= v:
            return False
        if op == "<=" and not version <= v:
            return False
        if op == ">" and not version > v:
            return False
        if op == "<" and not version < v:
            return False
        if op == "=" and not version == v:
            return False

    return ok


def get_patched_tag(versions, patched_version):
    patched_version = to_version(patched_version)
    if not patched_version:
        return None

    patched_tags = [t for t, v in versions.items() if v == patched_version] or [t for t, v in versions.items() if v[:3] == patched_version[:3]]
    if patched_tags:
        return max(patched_tags, key=versions.get)

    patched_tags = [t for t, v in versions.items() if v >= patched_version]
    if patched_tags:
        return min(patched_tags, key=versions.get)

    return None

def get_vulnerable_tag(versions, vulnerable_conditions):
    vulnerable_tags = [t for t, v in versions.items() if check(v, vulnerable_conditions)]

    if not vulnerable_tags:
        return None

    return max(vulnerable_tags, key=versions.get)

def get_fix_states(advisory, project, tag_commit, reference_commits):
    dst = []

    versions: dict[str, tuple] = {t: v for t in tag_commit if (v := to_version(t))}

    for v in advisory['vulnerabilities']:
        vulnerable_conditions = v["vulnerable_version_range"]
        patched_version = v["first_patched_version"]

        if not vulnerable_conditions or not patched_version:
            continue

        vulnerable_tag = get_vulnerable_tag(versions, vulnerable_conditions)
        if not vulnerable_tag:
            print(v)
            print('no vulnerable_tag')
            continue

        patched_tag = get_patched_tag(versions, patched_version)
        if not patched_tag:
            print(v)
            print('no patched_tag')
            continue

        if versions[patched_tag] <= versions[vulnerable_tag]:
            print(v)
            print(f'{patched_tag} <= {vulnerable_tag}')
            continue

        print(f'{vulnerable_tag} -> {patched_tag}')

        vulnerable_commit = tag_commit[vulnerable_tag]
        vulnerable_state = load_state(project, vulnerable_commit)
        if not vulnerable_state:
            continue

        patched_commit = tag_commit[patched_tag]
        patched_state = load_state(project, patched_commit)
        if not patched_state:
            continue

        date, commits = get_compare_commits(project, vulnerable_commit, patched_commit)


        for c in reference_commits:
            if c == patched_commit:
                continue

            if c in commits if commits else in_commits(project, vulnerable_commit, patched_commit, c):
                s = load_state(project, c)
                if s:
                    s['tag'] = {'vulnerable': vulnerable_tag, 'patched': patched_tag}
                    s['ancestor'] = {
                        'commit': s['parent'],
                        'date': get_date(project, s['parent'])
                    }
                    dst.append(s)

        s = patched_state
        s['ancestor'] = {
            'commit': vulnerable_commit,
            'date': date
        }
        s['tag'] = {'vulnerable': vulnerable_tag, 'patched': patched_tag}
        dst.append(s)

    states = {s['commit']: s for s in dst}
    return sorted(states.values(), key=lambda q: q['date'])
