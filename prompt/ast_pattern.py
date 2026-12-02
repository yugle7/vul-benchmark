from prompt.client import JsonApi
from prompt.utils import to_md, get_text, get_score, DESCRIPTION

PROMPT = 'v1'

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

AST nodes (list is not exhaustive; treat unlisted names as opaque structural tokens):
- roles/statements: INVOKE, NEW, ASSIGN, RETURN, VAR_DECL, DECL, PARAM, FIELD_ACCESS, METHOD_REF, if_statement, throw_statement,
  return_statement, expression_statement, static_initializer, method_declaration, constructor_declaration, lambda_expression.
- expressions: binary_expression unary_expression parenthesized_expression class_literal annotation_argument_list.
- fields: OBJECT, METHOD, ARGS, LEFT, RIGHT, OP, TYPE, VALUE, CONDITION, CONSEQUENCE, OPERAND.

## Task

Given the vulnerability description, vulnerable AST, and patched AST:

1. Compare vulnerable and patched ASTs.
2. Identify the minimal structural/security-relevant difference.
3. Generate ONE generalized regex pattern matching the vulnerable structure across different {language} projects.

### Roles

If the AST uses SOURCE_* / SINK_* / SANITIZER_* tokens, preserve them verbatim. Otherwise infer which nodes play those roles from the vulnerability description and the vulnerable-vs-patched difference.
Use the mapping internally; do not output it.

When multiple sink candidates exist, prefer the one closest to the untrusted source in the AST (the call that directly consumes the source variable).

### Structural difference

Identify what the patched AST adds or removes (guard, sanitizer, safe API, constant argument). Encode the absence positionally, since the allowed constructs do not include negative lookahead:

- If the patch inserts node G at position P in the vulnerable block, anchor the pattern on the node that occupies P in the vulnerable AST.
- If the patch replaces a sink call with a safe variant, match the sink's shape (OBJECT, METHOD, ARGS) and drop the safe variant.
- If the patch wraps the sink in an extra block/condition, match the unwrapped form directly under the enclosing block.
  
Only the difference inside the function body is security-relevant. Ignore differences in class fields, constructors, or unrelated declarations.

### Generalization

Do NOT depend on: local/param/class/package names, project-specific identifiers, specific literals, unrelated implementation details.

KEEP: important AST node types, security-relevant API names present in the AST, security-relevant AST relationships, structural context that separates the vulnerability from ordinary code.

Do not copy the AST wholesale. Use the minimum structure that reliably identifies the vulnerable behavior.

### Regex constraints

- Dialect: PCRE, DOTALL + MULTILINE.
- Allowed constructs ONLY: literal text, `.*?`, `\\s*`.
- No character classes, alternation, anchors, lookaround, or others.
- Must match a whole function node: (method_declaration ...), (constructor_declaration ...), (lambda_expression ...), or (static_initializer ...). Choose the smallest that contains the vulnerable structure.
- Prefer patterns where every `.*?` stays within a single statement or block. 
  Prefer anchoring on a concrete node (VAR_DECL, INVOKE, ...) rather than `.*?` when the next literal is a closing `)`.
- Describe the vulnerable, not the patched, behavior.
- Return exactly ONE pattern.

### Fallback

If the security-relevant difference cannot be expressed using only
literal text, `.*?`, and `\\s*` — e.g. it requires tracking a value
across statements, comparing two variable names, or asserting the
absence of a node — return the closest structural approximation and
set confidence <= 3. Do not introduce forbidden constructs.

### Confidence

- 8-10: security-relevant API names preserved, source->sink path visible, guard unambiguously absent.
- 6-7: API names preserved, but inference partly heuristic or AST unusually normalized.
- 4-5: API names normalized to _TYPE_/_CALL_, but structure still specific enough to be useful.
- 2-3: position-based only, or a fallback pattern returned under the Fallback rule.
- 0-1: example-specific or not generalizable.

Confidence measures cross-project reliability, not example fit.
"""


def CODE(before, after, S):
    return f"""
## Vulnerable AST
```ast
{S(before["context"])}
````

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
    "confidence": 0
}

confidence:
10 = highly reliable across unrelated projects
8-9 = strong indicator
6-7 = useful but somewhat ambiguous
4-5 = limited generalization
2-3 = weak / example-specific
0-1 = not useful

Confidence measures cross-project reliability, not how well the pattern matches the provided example.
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

{DESCRIPTION(q)}

{INSTRUCTIONS(q['language'])}

{CODE(before, after, S)}

{SCHEMA}
"""


class Client:
    client = JsonApi()

    def get(self, q, before, after, S):
        prompt = get_prompt(q, before, after, S)
        res = self.client.get(prompt)
        if not res:
            return None

        dst = parse(res)

        dst['prompt'] = PROMPT
        dst['model'] = self.client.model

        return dst


if __name__ == '__main__':
    pass