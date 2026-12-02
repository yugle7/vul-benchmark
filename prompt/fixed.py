from prompt.client import JsonApi
from prompt.utils import get_bool, get_score, get_text, DESCRIPTION, to_md

PROMPT = 'v1'

def SYSTEM(language):
    return f"You are a senior security researcher validating vulnerability fixes in {language} source-code."


INSTRUCTIONS = """
## Task

Determine whether AFTER is a genuine security fix for the vulnerability described by the CVE/CWE/summary.

A valid fix requires all of the following:

1. BEFORE contains the described vulnerability.
2. The vulnerable behavior is relevant to this function.
3. AFTER changes the vulnerable behavior or its security precondition.
4. The vulnerability is no longer exploitable through this function.

## Function identity

Check that BEFORE and AFTER implement the same logical function.
Renames, moved code, and harmless refactoring are allowed.
Different functionality means same_function=false.

## Vulnerability in BEFORE

Identify the concrete vulnerable behavior in BEFORE based on the CVE/CWE/summary.

Do not assume the function is vulnerable merely because it:

- handles user input;
- uses a dangerous-looking API;
- lacks generic validation;
- resembles a known vulnerable pattern.

The code must actually match the described vulnerability.

Use callers/callees/context when available to assess relevance and reachability.
Do not require complete end-to-end proof when the provided context is insufficient.

Tests, mocks, fixtures, examples, and unrelated helpers are not vulnerable
production code unless the evidence indicates otherwise.

## Fix in AFTER

Identify the security-relevant semantic change and verify that it prevents the vulnerable behavior identified in BEFORE.

A valid fix may:

- validate, sanitize, escape, authorize, or constrain input/state;
- remove or replace an unsafe operation;
- change arguments or control flow;
- prevent the vulnerable state;
- enforce the missing security property.

The vulnerable operation does not need to be removed if AFTER prevents the condition that made it exploitable.

Do not consider the change a fix if:

- the dangerous operation remains reachable through the same vulnerable path;
- validation is applied to the wrong value;
- validation happens after the dangerous operation;
- another equivalent vulnerable path remains;
- the change is only refactoring, logging, formatting, tests, or error-message changes.

Be conservative. Do not invent missing data flow or assume that a change is
security-related without code evidence.

## Change classification

Classify the primary type of the BEFORE-to-AFTER change:

- security_fix: fixes the vulnerability, with or without a new guard.
- guard_introduced: fixes the vulnerability by adding validation, a check, authorization, constraint, or other guard.
- logging_only: only changes logging, tracing, metrics, or diagnostics.
- refactor: changes code structure without changing relevant behavior.
- test: primarily changes tests, mocks, fixtures, or examples.
- unrelated: does not materially affect the vulnerable behavior or its fix.
- other: meaningful behavioral change that does not fit the above types.

Choose exactly one type.
"""

SCHEMA = """
## Output format

Output ONLY this JSON, no prose, no markdown, no fences.

{
  "same_function": true/false,
  "has_vulnerability": true/false,
  "fixes_vulnerability": true/false,
  "change_type": "security_fix" | "guard_introduced" | "logging_only" | "refactor" | "test" | "unrelated" | "other",
  "confidence": integer 0-10,
  "reasoning": "1-3 sentences"
}

same_function:
true only when BEFORE and AFTER implement the same logical function.

has_vulnerability:
true only when BEFORE actually contains the vulnerability described by the CVE/CWE/summary and it is relevant to this function.

fixes_vulnerability:
true only when AFTER removes, prevents, or makes safe the vulnerable behavior identified in BEFORE.

If the vulnerability is still exploitable in AFTER, fixes_vulnerability=false.

confidence - confidence in the overall assessment:
10 = direct, unambiguous evidence
8-9 = strong evidence
6-7 = plausible, some context is missing
4-5 = substantial ambiguity
2-3 = weak evidence
0-1 = almost no evidence

reasoning:
Explain the decisive security change from BEFORE to AFTER, or the decisive
reason why this is not a valid fix, in 1-3 sentences.

change_type:
Primary type of the BEFORE-to-AFTER change. Use exactly one listed type.
"""


def CODE(language: str, code: dict, title: str) -> str:
    return f"""
### {title}

- Package: {code.get('package', '')}
- Function: {code.get('name', '')}
- Inputs: {code.get('inputs', '')}
- Output: {code.get('output', '')}

```{language}
{code['snippet']}
```
**Callers/callees:**
```{language}
{code['context']}
```
"""


@to_md
def get_prompt(q: dict, before: dict, after: dict) -> str:
    return f"""
{SYSTEM(q['language'])}

{DESCRIPTION(q)}

{INSTRUCTIONS}

{CODE(q['language'], before, 'BEFORE')}

{CODE(q['language'], after, 'AFTER')}

{SCHEMA}
"""


def parse(res: dict) -> dict:
    same_function = get_bool(res.get('same_function'))
    has_vulnerability = get_bool(res.get('has_vulnerability'))
    fixes_vulnerability = get_bool(res.get('fixes_vulnerability'))
    return {
        'fixed': same_function and has_vulnerability and fixes_vulnerability,
        'change_type': res.get('change_type', 'other'),
        'confidence': get_score(res.get('confidence')),
        'reasoning': get_text(res.get('reasoning'))
    }


class Client:
    client = JsonApi()

    def get(self, q: dict, before: dict, after: dict) -> dict:
        prompt = get_prompt(q, before, after)
        res = self.client.get(prompt)
        if not res:
            return {}

        dst = parse(res)
        dst['prompt'] = PROMPT
        dst['model'] = self.client.model
        return dst
