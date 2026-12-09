from prompt.client import JsonApi, LLMError
from prompt.utils import clear, to_md, get_score, get_text

PROMPT = 'v2'


def SYSTEM(language):
    return f"""
You are an expert in software security and vulnerability analysis.

Decide whether two {language} vulnerabilities represent the same or closely related vulnerability detection pattern. The result is used to group vulnerability examples for automated vulnerability detection.
"""


INSTRUCTIONS = """
## Task

Using only the provided descriptions and vulnerable code, answer: "Could one generalized vulnerability detection rule reasonably detect both?"

Compare, in order of importance:

1. Root cause: the same underlying security flaw (e.g. missing input validation, missing output encoding, unsafe deserialization, insufficient authorization, path canonicalization failure, unrestricted resource consumption).
2. Vulnerable mechanism: the same dangerous operation or sink, missing protection or check, source-to-sink relationship, violated security property.
3. Detection structure: would a detector need to recognize essentially the same code structure (source, sink, how data or state reaches the operation, missing checks, control-flow conditions)?

Different APIs, names, classes, frameworks, input sources or application context are implementation details unless they change the security-relevant mechanism; context is only supporting evidence.
A shared CWE, language, framework, API, application domain or similar wording is not sufficient: one CWE can cover different mechanisms that need different rules.

Use only the provided information. If code is missing for one vulnerability, rely more on its description and lower the confidence; if it is missing for both, compare the descriptions only. Do not infer code behavior that is not shown. Do not reproduce the descriptions or code.
"""

SCHEMA = """
## Output format

Output ONLY this JSON, with no prose, markdown, or code fences.

{
  "similarity": integer 0-10,
  "confidence": integer 0-10,
  "reasoning": "1-3 sentences: the main similarity and the most important difference, if any"
}

similarity - how likely the same detection rule could identify both:
10 = essentially the same detection pattern, minor implementation differences
8-9 = same security mechanism, nearly the same detection structure
6-7 = same root cause and closely related mechanism, meaningful detection differences
4-5 = same broad weakness, substantially different detection mechanisms
2-3 = weak relationship, mainly a shared CWE or general security concept
0-1 = fundamentally different vulnerabilities

confidence - how strongly the provided description and code support the similarity:
10 = strong, consistent evidence; 8-9 = minor ambiguity; 6-7 = important information missing or ambiguous; 4-5 = relies substantially on assumptions; 2-3 = very little evidence; 0-1 = almost none.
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
        try:
            res = self.client.get(prompt)
        except LLMError:
            return {}  # the pair is left out, as before; the error was printed by the client
        if not res:
            return {}

        dst = parse(res)
        dst['prompt'] = PROMPT
        dst['model'] = self.client.model
        return dst
