import re


def get_bool(value):
    if value == 1:
        return True
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        value = value.lower()
        return value in ('yes', 'true', '1')
    return False


def get_score(value):
    if not value:
        return 0
    try:
        value = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(10, value))


def get_estimate(value):
    if value and isinstance(value, str):
        value = value.lower()
        if value in ("high", "medium"):
            return value
    return 'low'


def get_confidence(value):
    if value:
        if isinstance(value, float) or isinstance(value, int):
            return min(value, 1)
        if value == 'high':
            return 9
        if value == 'medium':
            return 6
    return 3


def get_text(value):
    return str(value) if value else ""


# Advisory boilerplate with no information about the vulnerability itself:
# reference lists, credits, "for more information" contact blocks.
NOISE_SECTION = re.compile(
    r'^[ \t]*(?:#{1,6}|\*\*)[ \t]*(?:references?|for more information|credits?|acknowledg\w+)\b'
    r'[^\n]*(?:\n(?![ \t]*#).*)*',
    re.MULTILINE | re.IGNORECASE,
)
MARKDOWN_LINK = re.compile(r'\[([^\]]*)\]\((?:https?://|mailto:)(?:[^()\s]|\([^)]*\))*\)')  # not code like a[0](1)


def clear(text: str) -> str:
    text = NOISE_SECTION.sub('', text)
    text = MARKDOWN_LINK.sub(r'\1', text)
    text = re.sub(r'^\s*#{1,6}\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n\s*\n', '\n\n', text)
    return text.strip()


def DESCRIPTION(q) -> str:
    cve_ids = ', '.join(q['cve_ids'])
    cwe_ids = ', '.join(q['cwe_ids'])
    summary = q.get('summary')
    details = clear(q['details'])

    dst = ["### Vulnerability description"]
    if cve_ids:
        dst.append(f"- CVE: {cve_ids}")
    if cwe_ids:
        dst.append(f"- CWE: {cwe_ids}")
    if summary:
        dst.append(f"- Summary: {summary}")
    if details:
        dst.append(f"- Details:\n{details}")

    return '\n\n'.join(dst)



def to_md(f):
    def wrapper(*args, **kwargs):
        return re.sub(r'\n{3,}', '\n\n', f(*args, **kwargs)).strip()

    return wrapper
