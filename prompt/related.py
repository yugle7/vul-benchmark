from prompt.client import JsonApi
from prompt.utils import clear, to_md, get_score, get_text

PROMPT = 'v1'


def SYSTEM(language):
    return f"""
You are an expert in software security and vulnerability analysis.

Your task is to determine whether two {language} vulnerabilities represent the same or closely related vulnerability detection pattern.

The result will be used to group vulnerability examples for automated vulnerability detection.

Focus on the underlying security mechanism, vulnerable code behavior, and the structure a detector would need to recognize.

Do not judge similarity based only on CWE, programming language, API names, frameworks, or application domain.
"""


INSTRUCTIONS = """
## Task

Compare Vulnerability A and Vulnerability B using only the provided vulnerability descriptions and vulnerable code.

The main question is:
"Could one generalized vulnerability detection rule reasonably detect both vulnerabilities?"

### Similarity criteria

Evaluate similarity in the following order of importance:

1. Root cause

Do they arise from the same underlying security flaw?

Examples:

- missing input validation
- missing output encoding
- unsafe deserialization
- insufficient authorization
- path canonicalization failure
- unrestricted resource consumption

A shared CWE is not sufficient. The same CWE can contain fundamentally different vulnerability mechanisms.

2. Vulnerable mechanism

Do they become vulnerable through the same security-relevant mechanism?

Consider:

- the dangerous operation or sink;
- the missing protection or security check;
- the source-to-sink relationship;
- the security-sensitive operation;
- the security property that is violated.

3. Detection-relevant structure

Would a generalized detector need to recognize essentially the same code structure in both cases?

Consider:

- the relevant source and sink;
- how data or state reaches the vulnerable operation;
- required transformations or missing checks;
- relevant control-flow conditions;
- the structural relationship between the involved operations.

Differences in concrete APIs, names, classes, or frameworks should not reduce similarity when the security-relevant structure is equivalent.

4. Context

Application context (web, database, CLI, framework, protocol, etc.) is only supporting evidence and must not dominate the assessment.

### Important distinctions

Do not consider vulnerabilities highly similar only because they:

- share the same CWE;
- use the same programming language;
- use the same framework or API;
- have similar CVE descriptions;
- occur in the same application domain.

Two vulnerabilities with the same CWE may require different detection rules if their vulnerable mechanisms are different.

Conversely, vulnerabilities may be highly similar even when:

- APIs are different;
- variable or class names are different;
- input sources are different;
- application contexts differ;
- exact code structure differs.

Focus on whether these differences are implementation details or change the security-relevant mechanism.

### Missing information

Use only the provided information.

If code is missing from one vulnerability, rely more on the description and reduce confidence.

If code is missing from both, compare descriptions only and use lower confidence.

Do not infer specific code behavior that is not supported by the provided evidence.

### Reasoning

Before producing the result, silently determine:

- whether the root causes are the same;
- whether the vulnerable mechanisms are the same, related, or different;
- whether the detection-relevant structure is shared;
- whether observed differences are implementation details or fundamental.

Then provide a concise explanation of the main similarity and the most important difference, if any.

Do not reproduce the vulnerability descriptions or code.
"""

SCHEMA = """
## Output format

Output ONLY this JSON, with no prose, markdown, or code fences.

{
  "similarity": integer 0-10,
  "confidence": integer 0-10,
  "reasoning": "1-3 sentences"
}

similarity - representing how likely the same vulnerability detection rule could identify both vulnerabilities:
10 = essentially the same detection pattern with only minor implementation differences
8-9 = same security mechanism and nearly the same detection structure
6-7 = same root cause and closely related mechanism, but meaningful detection differences
4-5 = same broad weakness, but substantially different detection mechanisms
2-3 = weak relationship, mainly shared CWE or general security concept
0-1 = fundamentally different vulnerabilities

confidence - representing how strongly the provided description and code support the similarity assessment:
10 = descriptions and code provide strong, consistent evidence
8-9 = sufficient evidence with only minor ambiguity
6-7 = useful evidence, but some important information is missing or ambiguous
4-5 = limited evidence; assessment relies substantially on assumptions
2-3 = very little evidence
0-1 = almost no reliable evidence

reasoning must briefly explain the main similarity and the most important difference, if any.
"""


def DESCRIPTION(q, title) -> str:
    summary = q.get('summary')
    details = clear(q['details'])

    dst = [f'### {title}']
    if summary:
        dst.append(f"- Summary: {summary}")
    if details:
        dst.append(f"- Details:\n{details}")

    return '\n\n'.join(dst)


def CODE(q, title):
    dst = []
    for u in q['updates']:
        if u.get('fixed'):
            dst.append(f"```{q['language']}\n{u['before']['snippet']}\n```")

    dst = [f'**{title}-{i}:**\n{code}' for i, code in enumerate(dst, 1)]
    return '\n\n'.join(dst)


@to_md
def get_prompt(src, dst):
    return f"""
{SYSTEM(src['language'])}

{INSTRUCTIONS}

{DESCRIPTION(src, 'Vulnerability A')}

{CODE(src, 'Vulnerable code A')}

{DESCRIPTION(dst, 'Vulnerability B')}

{CODE(dst, 'Vulnerable code B')}

{SCHEMA}
"""


def parse(res: dict) -> dict:
    return {
        'similarity': get_score(res.get('similarity')),
        'confidence': get_score(res.get('confidence')),
        'reasoning': get_text(res.get('reasoning')),
    }


class Client:
    client = JsonApi()

    def get(self, src, dst):
        prompt = get_prompt(src, dst)
        res = self.client.get(prompt)
        if not res:
            return {}

        dst = parse(res)
        dst['prompt'] = PROMPT
        dst['model'] = self.client.model
        return dst
