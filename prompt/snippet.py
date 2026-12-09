from prompt.client import JsonApi, LLMError
from prompt.utils import get_text, DESCRIPTION, to_md, get_score


PROMPT = 'v2'

def SYSTEM(language):
    return f"""
You are an expert in software security and static analysis.
Your task is to generate realistic vulnerable and fixed {language} code examples
for a given security weakness.

The examples will be used for semantic code search. Vulnerable examples should
represent realistic implementations of the same underlying security weakness
and preserve its characteristic security semantics.
"""


def INSTRUCTIONS(language):
    return f"""
## Task

Generate 2-5 new pairs of vulnerable and fixed {language} snippets when enough distinct realistic variants exist; prefer fewer high-quality pairs to redundant or artificial ones.

Identify the security property the description says is violated, and show how the same weakness would realistically look in other projects: vary how the vulnerable input, state or resource is introduced, the application operation involved, the control flow, names and surrounding logic, without changing the vulnerability class. Use the reference example only to understand the vulnerability, style and level of realism; do not copy its code, identifiers or control flow.

Each snippet must:

- be 5-20 lines of syntactically valid, idiomatic {language} with realistic names, common APIs and enough surrounding logic to be realistic, without unrelated boilerplate;
- vulnerable: clearly contain the vulnerable construct;
- fixed: remove the same vulnerability with the smallest realistic production-style change (input validation, output encoding, parameterized APIs, authorization checks, safe API alternatives, type or state validation, resource limits, secure configuration), preserving behavior and adding no unrelated refactoring or defensive code.

Avoid toy examples (a single dangerous call fed by user input), names like foo, bar, x, test, comments naming the vulnerability, TODO/FIXME/nosec markers, and complexity that obscures the weakness.

Before returning each pair, check that the vulnerable snippet really contains the weakness, the fix removes it without changing unrelated behavior, and the example is realistic, clearly within the vulnerability class, and meaningfully different from the reference and the other examples.
"""


def CODE(language, code, title):
    return f"""
**{title}**:
```{language}
{code["snippet"]}
```
"""


SCHEMA = """
## Output format

Output ONLY this JSON, with no prose, markdown, or code fences.

{
  "examples": [
    {
      "vulnerable_snippet": "code with \\n escapes",
      "fixed_snippet": "code with \\n escapes",
      "description": "one concise sentence describing the vulnerability and fix",
      "confidence": integer 0-10
    }
  ]
}

Snippets contain only source code: no markdown fences, file names or explanations. Escape the JSON correctly: \\n for newlines, escaped double quotes and backslashes.

confidence - how clearly the example is a realistic, cross-project instance of the specified vulnerability: 10 = canonical and highly realistic; 8-9 = strong; 6-7 = plausible but context-dependent; 4-5 = ambiguous or somewhat artificial; 2-3 = weak; 0-1 = does not reliably represent the weakness.
"""


@to_md
def get_prompt(q: dict, before: dict, after: dict) -> str:
    return f"""
{SYSTEM(q['language'])}

{INSTRUCTIONS(q['language'])}

{DESCRIPTION(q)}

### Reference example

{CODE(q['language'], before, 'Snippet before')}

{CODE(q['language'], after, 'Snippet after')}

{SCHEMA}
"""


def parse(res: dict) -> dict:
    return {
        'vulnerable_snippet': get_text(res.get('vulnerable_snippet')),
        'fixed_snippet': get_text(res.get('fixed_snippet')),
        'description': get_text(res.get('description')),
        'confidence': get_score(res.get('confidence')),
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
            return []

        dst = res.get('examples', [])

        def to(p):
            p = parse(p)
            p['prompt'] = PROMPT
            p['model'] = self.client.model
            return p

        return [to(p) for p in dst]
