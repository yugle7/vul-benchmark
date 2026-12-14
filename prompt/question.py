from prompt.utils import clear, to_md
import re

PROMPT = 'v5'


def SYSTEM(language):
    return f"You review {language} code for one vulnerability."


INSTRUCTIONS = """
Decide whether the TARGET FUNCTION contains a vulnerability of the same kind as the one described below: the same weakness and root cause. The function comes from another project, so its names, APIs, inputs and details may differ from the description.

Mark VULNERABLE only when all are true in the shown code:
- a dangerous operation or behavior of this kind is present;
- untrusted input or state can reach it;
- the required validation, sanitization or protection is absent.

Do not mark VULNERABLE from a dangerous-looking API or a name alone.
Do not assume that validation exists outside the shown code.

CONFIDENCE: 10 = directly proven by the shown code; 5 = plausible but important context is missing; 0 = no evidence.

VULNERABLE: all conditions hold.
NOT_VULNERABLE: the problem is absent, prevented, or cannot be reached.
UNCERTAIN: essential code is missing or the shown code is insufficient.
"""

SCHEMA = """
DECISION: VULNERABLE|NOT_VULNERABLE|UNCERTAIN
CONFIDENCE: 0-10
REASON: one short sentence
"""


def DESCRIPTION(q):
    ids = ', '.join(q['cve_ids'] + q['cwe_ids'])
    raw = q['details'] or ''

    details = clear(raw)

    return '\n'.join(filter(None, [ids, q.get('summary'), details]))


def CODE(language, snippet):
    return f"""
TARGET FUNCTION:

```{language}
{snippet}
```
"""


@to_md
def get_prompt(q: dict, snippet: str) -> str:
    return f"""
{SYSTEM(q['language'])}

{INSTRUCTIONS}

{SCHEMA}

{DESCRIPTION(q)}

{CODE(q['language'], snippet)}
"""


def parse(result: str) -> dict:
    dst = {
        'score': 0,
        'confidence': 0,
        'reason': None,
        'result': result,
        'error': None
    }

    if not result:
        dst['error'] = "no result"
        return dst

    m = re.search(
        r'\bDECISION\s*:\s*(NOT_VULNERABLE|NOT VULNERABLE|VULNERABLE|UNCERTAIN)\b',
        result,
        re.IGNORECASE,
    )

    if m:
        decision = m.group(1).upper()

        if 'UNCERTAIN' in decision:
            dst['score'] = 0.5
        elif 'NOT' not in decision:
            dst['score'] = 1
    else:
        dst['error'] = "no decision"

    m = re.search(
        r'\bCONFIDENCE\s*:\s*([0-9.,]+)\b',
        result,
        re.IGNORECASE,
    )
    if m:
        confidence = 0
        try:
            confidence = float(m.group(1).replace(',', '.').strip('.'))

        except Exception as e:
            print(e)

        dst['confidence'] = int(10 * confidence if confidence < 1 else min(10, confidence))

    elif not dst['error']:
        dst['error'] = 'no confidence'

    m = re.search(
        r'\bREASON\s*:\s*(.+)',
        result,
        re.IGNORECASE,
    )
    if m:
        dst['reason'] = ' '.join(m.group(1).split())

    return dst


if __name__ == '__main__':
    snippet = '''
public class ProductController {

    private final EntityManager entityManager;

    public ProductController(EntityManager entityManager) {
        this.entityManager = entityManager;
    }

    @GetMapping("/products")
    public List<Product> getProducts(@RequestParam("orderBy") String orderBy) {
        JPAQuery<Product> query = new JPAQuery<Product>(entityManager).from(product);
        PathBuilder<Product> pathBuilder = new PathBuilder<>(Product.class, "product");

        OrderSpecifier order = new OrderSpecifier(Order.ASC, pathBuilder.get(orderBy));
        JPAQuery<Product> orderedQuery = query.orderBy(order);
        return orderedQuery.fetch();
    }
}
'''
    q = {
        "id": "GHSA-6q3q-6v5j-h6vg",
        "cve_ids": ["CVE-2024-49203"],
        "cwe_ids": ["CWE-89"],
        "project": "OpenFeign/querydsl",
        "details": "### Summary\nThe order by method enables injecting HQL queries. This may cause blind HQL injection, which could lead to leakage of sensitive information, and potentially also Denial Of Service. This vulnerability is present since the original querydsl repository(https://github.com/querydsl/querydsl) where it was assigned preliminary CVE identifier **CVE-2024-49203**.\n\n### Details\nVulnerable code may look as follows:\n```\n@GetMapping\npublic List<Test> getProducts(@RequestParam(\"orderBy\") String orderBy) {\n    JPAQuery<Test> query = new JPAQuery<Test>(entityManager).from(test);\n    PathBuilder<Test> pathBuilder = new PathBuilder<>(Test.class, \"test\");\n\n    OrderSpecifier order = new OrderSpecifier(Order.ASC, pathBuilder.get(orderBy));\n    JPAQuery<Test> orderedQuery = query.orderBy(order);\n    return orderedQuery.fetch();\n}\n```\nWhere vulnerability is either caused by ```pathBuilder.get(orderBy)``` or the ```orderBy(order)``` method itself, based on where the security checks are expected.\n\n### PoC\nFull POC code is available in repository:\nhttps://github.com/CSIRTTrizna/CVE-2024-49203/\nWhen we take a look at source code shown in Details section the functionality is as follows:\n\n1) Create JPAQuery object instance:\n```\nJPAQuery<Test> query = new JPAQuery<Test>(entityManager).from(test);\n```\n\n2) Create OrderSpecifier object instance:\n```\nPathBuilder<Test> pathBuilder = new PathBuilder<>(Test.class, \"test\");\nOrderSpecifier order = new OrderSpecifier(Order.ASC, pathBuilder.get(orderBy));\n```\nWhere orderBy variable is user provided input.\n\n3) order and run the query\n```\nJPAQuery<Test> orderedQuery = query.orderBy(order);\norderedQuery.fetch();\n```\n\nWhen user goes to URL \n```/products?orderBy=name+INTERSECT+SELECT+t+FROM+Test+t+WHERE+(SELECT+cast(pg_sleep(10) AS text))='2'+ORDER+BY+t.id```\nThe generated query will look something like this:\n```\nselect test                                                                                                                                     \nfrom Test test\norder by test.name INTERSECT SELECT t FROM Test t WHERE (SELECT cast(pg_sleep(10) AS text))='2' ORDER BY t.id asc\n```\n\n#### Environment\n\nLibrary versions used in proof of concept to reproduce the vulnerability:\n```\nquerydsl-jpa: 6.8.0\nquerydsl-apt: 6.8.0\nhibernate-core: 6.1.1.Final\njakarta.persistence-api: 3.1.0\npostgresql: 42.7.4\n```\n\n### Impact\nThe vulnerability is HQL injection, so anyone using source code similar to one provided in details is exposed to potentional information leakage and denial of service.",
        "summary": "Querydsl vulnerable to HQL injection through orderBy",
        "language": "java",
    }
    print(get_prompt(q, snippet))
