from collections import defaultdict

from tools.const import print_module, CWE_GROUP, DATA_DIR
from tools.utils import load_examples


@print_module
def run_all(language):
    examples = load_examples(f'{DATA_DIR}/res/{language}/updates')

    year = defaultdict(int)
    severity = defaultdict(int)
    group = defaultdict(int)

    for q in examples:
        year[q['published'][:4]] += 1
        severity[q['severity']] += 1

        for cwe_id in q['cwe_ids']:
            cwe = int(cwe_id[4:])
            g = CWE_GROUP.get(cwe)
            if g:
                group[g] += 1

    print(year)
    print(severity)
    print(group)

if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
    run_all(args.language)
