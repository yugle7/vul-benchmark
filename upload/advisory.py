import re
from functools import lru_cache

from tools.load import github_get
from tools.utils import safe
from upload.version import to_version, is_release

MAX_LATER = 3  # later releases to try while the patched one is still vulnerable to another advisory of the weakness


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


def get_package_tags(tag_commit, package):
    """The package's tags: in a repository of several packages they start with its name, as 'providers-ssh/2.4.0'."""
    prefix = lambda t: re.sub(r'[^a-z0-9]', '', re.sub(r'v?\d.*', '', t.lower()))
    name = re.sub(r'[^a-z0-9]', '', package.lower())
    own = {t: c for t, c in tag_commit.items() if (p := prefix(t)) and name.endswith(p)}
    return own or {t: c for t, c in tag_commit.items() if not prefix(t)} or tag_commit


def get_fix_states(advisory, project, tag_commit, reference_commits, others):
    """For each vulnerable range of the advisory, the last vulnerable release and the release that fixed it.
    The patched release moves up to MAX_LATER releases on while another advisory of the package with a shared CWE
    still covers it. others: package name -> [(id, CWE ids, vulnerable range)] of all advisories."""
    dst = []
    cwes = {w['cwe_id'] for w in advisory['cwes']}

    for v in advisory['vulnerabilities']:
        patched = to_version(v['first_patched_version'] or '')
        if not v['vulnerable_version_range'] or not patched:
            continue

        tags = get_package_tags(tag_commit, v['package']['name'])
        versions = {t: x for t in tags if (x := to_version(t))}
        vulnerable = [t for t, x in versions.items() if is_release(x) and check(x, v['vulnerable_version_range'])]
        later = sorted((t for t, x in versions.items() if x == patched or is_release(x) and x > patched), key=versions.get)
        if not vulnerable or not later:
            continue

        vulnerable_tag = max(vulnerable, key=versions.get)
        if reference_commits and all(is_ahead(project, c, tags[vulnerable_tag]) for c in reference_commits):
            continue  # the vulnerable release already has every commit the advisory links to: wrong tags

        still = {t: [i for i, c, r in others[v['package']['name'].lower()]
                     if i != advisory['ghsa_id'] and c & cwes and check(versions[t], r)] for t in later[:MAX_LATER + 1]}
        patched_tag = next((t for t in still if not still[t]), later[0])

        data = github_get(f"repos/{project}/compare/{tags[vulnerable_tag]}...{tags[patched_tag]}")
        # a vulnerable release may be on its own branch (release/1.5 vs 1.6.0 on main); the patched one must be newer
        state = data and data['status'] in ('ahead', 'diverged') and load_state(project, tags[patched_tag])
        if state:
            dst.append({
                **state,
                'ancestor': {'commit': tags[vulnerable_tag], 'date': data['base_commit']['commit']['committer']['date']},
                'tag': {'vulnerable': vulnerable_tag, 'patched': patched_tag, 'still_vulnerable': still[patched_tag]}
            })

    return dst
