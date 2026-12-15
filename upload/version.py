import base64
import json
import re
from functools import cache

from tools.load import github_get

notes = {'dev': -5, 'alpha': -4, 'beta': -3, 'milestone': -2, 'rc': -1, 'final': 0, 'post': 1}
short = {'a': 'alpha', 'b': 'beta', 'c': 'rc', 'pre': 'rc'}  # PEP 440: 1.0a1, 2.0b3, 3.0c1


@cache
def to_version(tag):
    tag = tag.lower().replace('-', '.').replace('_', '.')
    tag = re.sub(r'(?<=\d)\.?(a|b|c|pre)(?=\.?\d)', lambda m: f'.{short[m[1]]}.', tag)
    tag = re.sub(r'(final|rc|alpha|beta|milestone|dev|post)', r'.\1.', tag)
    tag = re.sub(r'\.m(\d+)', r'.milestone.\1.', tag)

    m = re.findall(r'v?(\d+(?:\.|\d+|final|rc|alpha|beta|milestone|dev|post)*)', tag)
    if not m:
        return None

    t = [q.split('.') for q in m]
    v = [int(q) if q.isdigit() else notes[q] for q in max(t, key=len) if q] + [0, 0, 0, 0]

    return tuple(v[:5])


def is_release(version):
    return min(version) >= 0  # not dev, alpha, beta, milestone or rc


def get_gradle_property(project, commit, name):
    data = github_get(
        f"repos/{project}/contents/gradle.properties",
        ref=commit,
    )

    if not data or data.get("type") != "file":
        return ''

    try:
        content = base64.b64decode(data["content"]).decode()
    except (UnicodeDecodeError, ValueError):
        return ''

    m = re.search(
        rf'(?mi)^\s*{re.escape(name)}\s*=\s*([^\s#]+)',
        content,
    )
    return m[1] if m else ''


def parse_version(project, commit, path) -> str:
    data = github_get(f"repos/{project}/contents/{path}", ref=commit)

    if not data or data.get("type") != "file":
        return ''

    try:
        content = base64.b64decode(data["content"]).decode()
    except (UnicodeDecodeError, ValueError):
        return ''

    name = path.rsplit('/', 1)[-1]

    # pom.xml
    if name == "pom.xml":
        content = re.sub(
            r"<parent\b[^>]*>.*?</parent\s*>",
            "",
            content,
            flags=re.DOTALL,
        )
        content = re.sub(r"<dependenc.*", '', content)

        m = re.search(
            r"<version>\s*([^<\s]+)\s*</version>",
            content,
        )
        if not m:
            return ''

        version = m[1]

        if "${" not in version:
            return version

        properties = dict(re.findall(
            r"<([A-Za-z0-9_.-]+)>\s*([^<]+?)\s*</\1>",
            content,
        ))

        return re.sub(
            r"\$\{([^}]+)\}",
            lambda m: properties.get(m[1], m[0]),
            version,
        )

    # package.json
    if name == "package.json":
        try:
            return json.loads(content).get("version", '')
        except (ValueError, TypeError):
            return ''

    # package-lock.json
    if name == "package-lock.json":
        try:
            obj = json.loads(content)
            return (
                    obj.get("packages", {}).get("", {}).get("version")
                    or obj.get("version", '')
            )
        except (ValueError, TypeError):
            return ''

    # Cargo.toml
    if name == "Cargo.toml":
        m = re.search(
            r'(?ms)^\s*\[package\]\s*(.*?)(?=^\s*\[|\Z)',
            content,
        )
        if m:
            v = re.search(
                r'(?m)^\s*version\s*=\s*["\']([^"\']+)["\']',
                m[1],
            )
            return v[1] if v else ''

        return ''

    # pyproject.toml
    if name == "pyproject.toml":
        for section in ("project", "tool.poetry"):
            m = re.search(
                rf'(?ms)^\s*\[{re.escape(section)}\]\s*(.*?)(?=^\s*\[|\Z)',
                content,
            )
            if m:
                v = re.search(
                    r'(?m)^\s*version\s*=\s*["\']([^"\']+)["\']',
                    m[1],
                )
                if v:
                    return v[1]

        return ''

    # build.gradle / build.gradle.kts
    if name in ("build.gradle", "build.gradle.kts"):
        m = re.search(
            r'(?m)^\s*version\s*=\s*["\']([^"\']+)["\']',
            content,
        )
        if m:
            return m[1]

        m = re.search(
            r'(?m)^\s*version\s+["\']([^"\']+)["\']',
            content,
        )
        if m:
            return m[1]

        if re.search(
                r'(?m)^\s*version\s*=\s*'
                r'(?:project\.)?(?:findProperty|property)\(["\']version["\']\)',
                content,
        ):
            return get_gradle_property(project, commit, "version")

        return ''

    # gradle.properties
    if name == "gradle.properties":
        m = re.search(
            r'(?mi)^\s*version\s*=\s*([^\s#]+)',
            content,
        )
        return m[1] if m else ''

    # setup.cfg
    if name == "setup.cfg":
        m = re.search(
            r'(?mi)^\s*version\s*=\s*([^\s#]+)',
            content,
        )
        return m[1] if m else ''

    # setup.py
    if name == "setup.py":
        m = re.search(
            r'(?s)\bsetup\s*\(.*?\bversion\s*=\s*["\']([^"\']+)["\']',
            content,
        )
        return m[1] if m else ''

    # VERSION, VERSION.txt, version.txt
    if name in ("VERSION", "VERSION.txt", "version.txt"):
        return content.strip().splitlines()[0].strip()

    return ''


def get_version(project: str, commit: str, path: str) -> tuple:
    v = parse_version(project, commit, path)
    return to_version(v) if v else ()


def find_version(project: str, version: tuple):
    version_files = [
        "pom.xml",
        "package.json",
        "package-lock.json",
        "build.gradle",
        "build.gradle.kts",
        "gradle.properties",
        "Cargo.toml",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "VERSION",
        "VERSION.txt",
        "version.txt",
    ]

    tree = github_get(f"repos/{project}/git/trees/HEAD", recursive=1)
    if not tree:
        return None

    files = {item["path"] for item in tree["tree"] if item["type"] == "blob"}
    paths = [path for path in version_files if path in files]

    newest_commit = None
    for path in paths:
        page = 0

        while True:
            page += 1

            commits = github_get(f"repos/{project}/commits", path=path, per_page=100, page=page)
            if not commits:
                break

            oldest_version = get_version(project, commits[-1]['sha'], path)

            if oldest_version >= version:
                newest_commit = commits[-1]['sha']
                continue

            i = 0
            j = len(commits)

            commits = [newest_commit] + [c['sha'] for c in commits]

            while j - i > 1:
                m = (i + j) // 2

                v = get_version(project, commits[m], path)
                if v >= version:
                    j = m
                else:
                    i = m

            return commits[i], commits[j]

    return None


if __name__ == '__main__':
    pass
