from prompt.client import JsonApi, LLMError
from prompt.utils import get_bool, get_score, get_text, DESCRIPTION, to_md
from tools.const import SKIP_TEST_UPDATES
from tools.utils import is_test_update, is_test_path

PROMPT = 'v4'


def SYSTEM(language):
    return f"You are a senior security researcher validating vulnerability fixes in {language} source-code."


INSTRUCTIONS = """
## Task

Decide whether AFTER is a genuine security fix, in this function, for the vulnerability described by the CVE/CWE/summary.
Use callers/callees and context when available to assess relevance and reachability. Do not require complete end-to-end proof when the context is insufficient, and do not invent missing data flow.
BEFORE is from the last vulnerable release and AFTER from the release that fixed the vulnerability, so the change may also hold unrelated work. The commits the advisory links to, when shown, are hints to its fix: they may be partial or unrelated, and they may change code outside this function (a new helper, a constant, a regex) that completes the fix of this function.

### same_function

BEFORE and AFTER implement the same logical function. Renames, moved code and harmless refactoring are allowed; different functionality is not.

### has_vulnerability

BEFORE contains the concrete vulnerable behavior described, and it is relevant to this function. These alone are not enough: handling user input, using a dangerous-looking API, lacking generic validation, resembling a known vulnerable pattern. Tests, mocks, fixtures, examples and unrelated helpers are not vulnerable production code unless the evidence says otherwise.

### fixes_vulnerability

AFTER, with the rest of the fix, makes that behavior unexploitable through this function: it validates, sanitizes, escapes, authorizes or constrains input/state, removes or replaces the unsafe operation, changes arguments or control flow, or enforces the missing security property. The unsafe operation may remain if AFTER prevents the condition that made it exploitable, for example through a changed constant or a new helper it calls. A partial fix counts: other paths may remain vulnerable.
It is not a fix if the dangerous operation is still reachable through the same vulnerable path, validation is applied to the wrong value or after the dangerous operation, or the change is only refactoring, logging, formatting, tests or error messages.

Be conservative: do not assume a change is security-related without code evidence.

### change_type

The primary kind of the BEFORE-to-AFTER change, exactly one of:
security_fix (fixes the vulnerability), guard_introduced (fixes it by adding validation, a check, authorization or another guard), logging_only (only logging, tracing, metrics or diagnostics), refactor (structure only, no relevant behavior change), test (tests, mocks, fixtures, examples), unrelated (does not affect the vulnerable behavior or its fix), other (any other behavioral change).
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
  "reasoning": "1-3 sentences: the decisive security change, or why this is not a valid fix"
}

confidence in the overall assessment: 10 = direct, unambiguous evidence; 8-9 = strong; 6-7 = plausible, some context missing; 4-5 = substantial ambiguity; 2-3 = weak; 0-1 = almost no evidence.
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


MAX_DIFF = 6000  # characters of a linked commit's diff in a prompt


def FIX(q: dict) -> str:
    """The commits the advisory links to: their messages and diffs outside tests, so that a fix outside the function is
    visible. They may be partial or unrelated: the function itself comes from the release diff."""
    dst = []
    for s in q.get('references', []):
        diff = '\n'.join(f"--- {c['filename']}\n{c['patch']}" if 'patch' in c else f"--- {c['filename']}: {c['status']}"
                         for c in s.get('changes', []) if not is_test_path(c['filename']))
        dst.append(f"- Message: {s.get('message', '').strip()[:500]}\n\n```diff\n{diff[:MAX_DIFF]}\n```")
    return '### Commits the advisory links to\n\n' + '\n\n'.join(dst) if dst else ''


@to_md
def get_prompt(q: dict, before: dict, after: dict) -> str:
    return f"""
{SYSTEM(q['language'])}

{INSTRUCTIONS}

{DESCRIPTION(q)}

{FIX(q)}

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
        if SKIP_TEST_UPDATES and is_test_update(before, after):
            return {'fixed': False, 'change_type': 'test', 'skipped': 'test_path'}

        prompt = get_prompt(q, before, after)
        try:
            res = self.client.get(prompt)
        except LLMError as e:
            # No verdict: keep it distinguishable from an LLM answer of "not fixed".
            return {'error': str(e)}
        if not res:
            return {}

        dst = parse(res)
        dst['prompt'] = PROMPT
        dst['model'] = self.client.model
        return dst
