from prompt.client import JsonApi
from prompt.utils import get_text, get_score, DESCRIPTION, to_md


PROMPT = 'v1'

def SYSTEM(language):
    return f"""
You are an expert in software security and static analysis.
Your task is to generate generalized regex patterns for detecting {language} source-code
vulnerabilities described by a CWE/CVE and vulnerability description.

Patterns will be applied to source code from projects different from the
example. Focus on the underlying vulnerable construct, not on project-specific
implementation details.
"""


INSTRUCTIONS = """
## Task

Analyze the vulnerability and the BEFORE/AFTER code, then
generate 2-4 useful regex patterns when they provide distinct coverage.

First identify the security root cause described by the CWE and vulnerability
description. Then determine the concrete source-code construct that makes the
code vulnerable. Use BEFORE and AFTER to confirm the vulnerable construct and
distinguish it from the fix.

Patterns must generalize across projects. They should remain useful when class,
method, variable, package, literal, and formatting details change.

Use:

- `\\w+` or `[A-Za-z_]\\w*` for arbitrary identifiers
- `\\s*` for insignificant whitespace
- `.*?` for arbitrary code where appropriate
- standard-library or well-known framework APIs when they are relevant to the
  vulnerability

Do not use:

- project-specific class or method names
- project-specific constants or strings
- package names
- identifiers whose only purpose is to match the given example

Prefer the smallest stable construct that identifies the weakness. Do not
encode surrounding code unless it is necessary to distinguish the vulnerable
construct from benign or fixed code.

A pattern should describe the vulnerable behavior itself, not reproduce the
BEFORE code.

When possible, cover distinct syntactic manifestations or useful levels of generality. Avoid redundant patterns.

A pattern should not match the fixed construct when the BEFORE/AFTER pair
provides a syntactic distinction between vulnerable and fixed code.

Each pattern must be valid Python regex. Use DOTALL or MULTILINE only when
actually required by the pattern.
"""

SCHEMA = """
## Output format

Output ONLY this JSON, with no prose, markdown, or code fences.

{
  "patterns": [
    {
      "vulnerable_pattern": "python-compatible regex",
      "flags": [],
      "description": "what vulnerable construct this detects",
      "confidence": integer 0-10,
      "reasoning": "1-3 sentences explaining why this pattern represents the vulnerability and generalizes across projects"
    }
  ]
}

flags - must contain "DOTALL" and/or "MULTILINE", but only when actually required by the pattern.

confidence - confidence in the overall assessment:
10 = highly reliable CWE-level generalization
8-9 = strong generalization with minimal assumptions
6-7 = plausible generalization but depends on some syntactic assumptions
4-5 = substantial ambiguity or limited generalization
2-3 = weak or mostly example-specific
0-1 = not useful for cross-project detection.
"""


def CODE(language, code, title):
    return f"""
**{title}:**
```{language}
{code["snippet"]}
```
"""


@to_md
def get_prompt(q: dict, before: dict, after: dict) -> str:
    return f"""
{SYSTEM(q['language'])}

{DESCRIPTION(q)}

{INSTRUCTIONS}

{CODE(q['language'], before, 'Vulnerable method code')}

{CODE(q['language'], after, 'Safe method code')}

{SCHEMA}
"""


def parse(res: dict) -> dict:
    return {
        'pattern': res.get('vulnerable_pattern'),
        'flags': res.get('flags', []),
        'confidence': get_score(res.get('confidence')),
        'description': get_text(res.get('description')),
        'reasoning': get_text(res.get('reasoning'))
    }


class Client:
    client = JsonApi()

    def get(self, q, before, after):
        prompt = get_prompt(q, before, after)
        res = self.client.get(prompt)
        if not res:
            return {}

        dst = res.get('patterns', [])

        def to(p):
            p = parse(p)
            p['prompt'] = PROMPT
            p['model'] = self.client.model
            return p

        return [to(p) for p in dst]
