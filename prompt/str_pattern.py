from prompt.client import JsonApi, LLMError
from prompt.utils import get_text, get_score, DESCRIPTION, to_md


PROMPT = 'v2'

def SYSTEM(language):
    return f"""
You are an expert in software security and static analysis.
Generate generalized regex patterns that detect the {language} vulnerability described by a CWE/CVE and its description, in the source code of projects other than the example.
"""


INSTRUCTIONS = """
## Task

Identify the security root cause, then the concrete source-code construct that makes the code vulnerable; use BEFORE and AFTER to confirm that construct and to tell it from the fix.
Generate 2-4 patterns when they give distinct coverage (different syntactic manifestations or levels of generality); no redundant ones.

Each pattern must:

- describe the vulnerable construct itself, not reproduce the BEFORE code;
- be the smallest stable construct that identifies the weakness, with surrounding code only where it separates vulnerable from benign or fixed code;
- survive changes of class, method, variable, package, literal and formatting: use `\\w+` or `[A-Za-z_]\\w*` for identifiers, `\\s*` for whitespace, `.*?` for arbitrary code, and standard-library or well-known framework APIs when relevant to the vulnerability; never project-specific names, constants, strings or packages;
- not match the fixed construct, when BEFORE and AFTER differ syntactically;
- be a valid Python regex; use DOTALL or MULTILINE only when required.
"""

SCHEMA = """
## Output format

Output ONLY this JSON, with no prose, markdown, or code fences.

{
  "patterns": [
    {
      "vulnerable_pattern": "python regex as a JSON string (\\\\w+ for \\w+)",
      "flags": [],
      "description": "what vulnerable construct this detects",
      "confidence": integer 0-10,
      "reasoning": "1-3 sentences: why it represents the vulnerability and generalizes across projects"
    }
  ]
}

flags: "DOTALL" and/or "MULTILINE", only when the pattern requires them.

confidence - cross-project reliability: 10 = highly reliable CWE-level generalization; 8-9 = strong, minimal assumptions; 6-7 = plausible, depends on syntactic assumptions; 4-5 = substantial ambiguity or limited generalization; 2-3 = weak or mostly example-specific; 0-1 = not useful.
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

{INSTRUCTIONS}

{DESCRIPTION(q)}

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
        try:
            res = self.client.get(prompt)
        except LLMError:
            return []
        if not res:
            return {}

        dst = res.get('patterns', [])

        def to(p):
            p = parse(p)
            p['prompt'] = PROMPT
            p['model'] = self.client.model
            return p

        return [to(p) for p in dst]
