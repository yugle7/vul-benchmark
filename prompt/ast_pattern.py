from prompt.client import JsonApi, LLMError
from prompt.utils import to_md, get_text, get_score, DESCRIPTION

PROMPT = 'v2'

def SYSTEM(language):
    return f"""
You are an expert in {language} security and static analysis.

Generate ONE generalized regex for finding functions containing the vulnerability below. The regex is applied to Tree-sitter {language} ASTs rendered as S-expressions from unrelated projects.
"""


def INSTRUCTIONS(language):
    return f"""
Normalized AST tokens:
_VAR_       arbitrary variable
_TYPE_      arbitrary type
_LIT_       arbitrary literal
_CALL_      arbitrary method call
_STR_       string literal
_NUM_       numeric literal
_BOOL_      boolean literal
_NULL_      null
_TRUE_      true
_FALSE_     false
_THIS_      this
_SUPER_     super
TYPE_X      significant type X
SOURCE_X    untrusted-data source
SINK_X      security-sensitive sink
SANITIZER_X sanitizer/validator

AST nodes (not exhaustive; treat unlisted names as opaque structural tokens):
- roles/statements: INVOKE, NEW, ASSIGN, RETURN, VAR_DECL, DECL, PARAM, FIELD_ACCESS, METHOD_REF, plus grammar nodes such as if_statement, throw_statement, expression_statement, method_declaration, lambda_expression.
- fields: OBJECT, METHOD, ARGS, LEFT, RIGHT, OP, TYPE, VALUE, CONDITION, CONSEQUENCE, OPERAND.

## Task

From the vulnerability description, the vulnerable AST and the patched AST, find the minimal security-relevant structural difference and write ONE regex that matches the vulnerable structure in other {language} projects. Describe the vulnerable behavior, not the patched one.

### Roles

If the AST uses SOURCE_* / SINK_* / SANITIZER_* tokens, preserve them verbatim. Otherwise infer which nodes play those roles from the description and the vulnerable-vs-patched difference. Use this mapping internally; do not output it.
With several sink candidates, prefer the one closest to the untrusted source (the call that directly consumes the source variable).

### Structural difference

Find what the patch adds or removes (guard, sanitizer, safe API, constant argument). Only differences inside the function body are security-relevant; ignore class fields, constructors and unrelated declarations.
Negative lookahead is not allowed, so encode an absence positionally:

- the patch inserts node G at position P in the vulnerable block: anchor on the node that occupies P in the vulnerable AST;
- the patch replaces a sink call with a safe variant: match the sink's shape (OBJECT, METHOD, ARGS) and drop the safe variant;
- the patch wraps the sink in an extra block/condition: match the unwrapped form directly under the enclosing block.

### Generalization

Do NOT depend on local/param/class/package names, project-specific identifiers, specific literals or unrelated details.
KEEP important node types, security-relevant API names present in the AST, security-relevant relationships, and the context that separates the vulnerability from ordinary code: the minimum structure that reliably identifies the vulnerable behavior, not the AST copied wholesale.

### Regex constraints

- Allowed constructs ONLY: literal text, `.*?`, `\\s*`. The parentheses of the S-expression are literal text: write `\\(` and `\\)`. No character classes, alternation, anchors, lookaround or others.
- Match one whole function node, the smallest that contains the vulnerable structure: the definition node directly under the root, e.g. `(method_declaration ...)` in Java or `(function_definition ...)` in Python (also constructors, lambdas, static initializers).
- Keep every `.*?` within a single statement or block. Prefer anchoring on a concrete node (VAR_DECL, INVOKE, ...) over `.*?` when the next literal is a closing `)`.
- Write the regex as a JSON string (double every backslash). Return exactly ONE pattern.

### Fallback

If the security-relevant difference cannot be expressed with only those constructs (e.g. it needs a value tracked across statements, a comparison of two variable names, or the absence of a node), return the closest structural approximation with confidence <= 3. Never use forbidden constructs.
"""


def CODE(before, after, S):
    return f"""
## Vulnerable AST
```ast
{S(before["context"])}
```

## Fixed AST
```ast
{S(after["context"])}
```

"""


SCHEMA = """
## Output

Return ONLY valid JSON:
{
  "pattern": "regular expression",
  "description": "short explanation of the vulnerable behavior matched by the pattern",
  "confidence": integer 0-10
}

confidence is cross-project reliability, not how well the pattern fits the example:
8-10 = security-relevant API names preserved, source->sink path visible, guard unambiguously absent
6-7 = API names preserved, but inference partly heuristic or AST unusually normalized
4-5 = API names normalized to _TYPE_/_CALL_, but structure still specific enough to be useful
2-3 = position-based only, or a fallback pattern
0-1 = example-specific or not generalizable
"""


def parse(res):
    return {
        'pattern': get_text(res.get('pattern')),
        'description': get_text(res.get('description')),
        'confidence': get_score(res.get('confidence')),
    }


@to_md
def get_prompt(q, before, after, S):
    return f"""
{SYSTEM(q['language'])}

{INSTRUCTIONS(q['language'])}

{DESCRIPTION(q)}

{CODE(before, after, S)}

{SCHEMA}
"""


class Client:
    client = JsonApi()

    def get(self, q, before, after, S):
        prompt = get_prompt(q, before, after, S)
        try:
            res = self.client.get(prompt)
        except LLMError:
            return None
        if not res:
            return None

        dst = parse(res)

        dst['prompt'] = PROMPT
        dst['model'] = self.client.model

        return dst


if __name__ == '__main__':
    pass