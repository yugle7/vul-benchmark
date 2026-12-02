from prompt.client import JsonApi
from prompt.utils import get_text, DESCRIPTION, to_md, get_score


PROMPT = 'v1'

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

Generate 2-5 new pairs of vulnerable and fixed code snippets when enough
distinct realistic variants exist. Prefer fewer high-quality examples over
redundant or artificial variations.

### Core objective

Identify the underlying security property violated by the vulnerability
description. Generate different realistic implementations of that same
weakness, rather than variations of the reference code.

The vulnerable snippets should share the same core security semantics, while
varying their surrounding application context.

The fixed snippet in each pair must eliminate the same vulnerability with the
smallest realistic change.

### Generalization

Use different realistic contexts where appropriate:

- different ways vulnerable input, state, or resources are introduced
- different application operations involved in the weakness
- different control-flow structures
- different variable and method names
- different surrounding application logic

Do not force variations that change the underlying vulnerability class.

Keep the core security property consistent across all examples.

### Code requirements

Each snippet must:

- be 5-20 lines long
- contain enough surrounding logic to make the vulnerability realistic, without adding unrelated boilerplate
- be syntactically valid {language}
- use realistic names, common APIs, and idiomatic {language} constructs
- clearly contain the vulnerable construct

Avoid:

- toy examples such as a single dangerous call with user input
- artificial variable names such as foo, bar, x, test
- comments explicitly identifying the vulnerability
- TODO, FIXME, nosec, or similar security markers
- unnecessary boilerplate
- unrelated functionality
- overly complex examples that obscure the vulnerability
- copying the reference example's structure or identifiers

### Vulnerable and fixed versions

The vulnerable version must contain the actual security weakness.

The fixed version should preserve the original behavior and change only what is
necessary to remove or mitigate the vulnerability.

Prefer realistic fixes used in production code, such as:

- input validation
- output encoding
- parameterized APIs
- authorization checks
- safe API alternatives
- type or state validation
- resource limits
- secure configuration

Do not introduce unrelated refactoring or defensive code that is not required
for the security fix.

### Semantic-search quality

The vulnerable examples should be semantically close to real-world instances
of the target weakness.

Prefer distinct manifestations of the same root cause over superficial rewrites of the reference example.

Each example should answer:

"What would this vulnerability realistically look like in another project?"

Use the reference BEFORE/AFTER only to understand the vulnerability, coding style, 
and expected level of realism. Do not copy its code, identifiers, or exact control flow.

### Validation

Before returning each pair, verify:

1. The vulnerable snippet actually contains the described security weakness.
2. The fixed snippet removes or mitigates that weakness.
3. The fix does not unnecessarily change unrelated behavior.
4. The example is realistic enough to occur in a real project.
5. The example is meaningfully different from the reference and other generated examples.
6. The example remains clearly within the specified vulnerability class.

Do not generate redundant examples merely to reach the requested count.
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
      "confidence": 0
    }
  ]
}

Generate 2-5 examples when enough distinct realistic variants exist.

confidence - measures how clearly this example represents a realistic, cross-project instance of the specified vulnerability:
10 = canonical and highly realistic manifestation
8-9 = strong realistic manifestation
6-7 = plausible but somewhat context-dependent
4-5 = ambiguous or somewhat artificial
2-3 = weak representation
0-1 = does not reliably represent the target weakness

The snippets must contain only source code. Do not include markdown fences,
file names, or explanations inside the snippet fields.

Escape the JSON correctly. Use \\n for newlines and escape double quotes and
backslashes according to JSON syntax.
"""


@to_md
def get_prompt(q: dict, before: dict, after: dict) -> str:
    return f"""
{SYSTEM(q['language'])}

{DESCRIPTION(q)}

{INSTRUCTIONS}

### Reference example

Use this example only to understand the vulnerability, coding style, and
expected level of realism. Do not copy its implementation.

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
        res = self.client.get(prompt)
        if not res:
            return []

        dst = res.get('examples', [])

        def to(p):
            p = parse(p)
            p['prompt'] = PROMPT
            p['model'] = self.client.model
            return p

        return [to(p) for p in dst]
