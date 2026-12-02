import json
import os
from collections import Counter

from tools.utils import load_examples
from tools.const import is_selected, WORK_DIR, MAX_FILES_COUNT, CWE_GROUP, DATA_DIR


def run_all(language):
    examples = load_examples(f'{DATA_DIR}/res/{language}/updates')

    print(f'- уязвимостей до {MAX_FILES_COUNT} файлов:', len(examples))
    print('- в наших списках CWE:', sum(is_selected(q) for q in examples))

    examples = [q for q in examples if any(u.get('fixed') for u in q['updates'])]
    print('- есть исправления уязвимости:', len(examples))

    examples = [q for q in examples if 'related' in q]
    ids = {q['id'] for q in examples}

    for q in examples:
        if 'related' in q:
            q['related'] = [r for r in q['related'] if not r.get('error') and r['similarity'] >= 5 and r['id'] in ids]
            n = 0
            for r in q['related']:
                if n and r['similarity'] < 7:
                    break
                n += 1
                if n >= 7:
                    break
            q['related'] = q['related'][:n]

    examples = [q for q in examples if q['related']]
    print('- нашлись похожие:', len(examples))

    cwes = Counter()
    for q in examples:
        for cwe_id in q['cwe_ids']:
            cwes[cwe_id] += 1

    work_dir = f'{WORK_DIR}/dst/{language}/sampled'
    os.makedirs(work_dir, exist_ok=True)

    for q in examples:
        q['sampled'] = True
        if q['severity'] == 'medium':
            n = min([cwes[cwe_id] for cwe_id in q['cwe_ids'] if cwe_id in cwes], default=0)
            if n > 30:
                for cwe_id in q['cwe_ids']:
                    if cwe_id in cwes:
                        cwes[cwe_id] -= 1
                q['sampled'] = False

        with open(f'{work_dir}/{q["id"]}.json', 'w', encoding='utf-8') as dst:
            json.dump(q, dst, ensure_ascii=False)

    print('- отобраны с более высоким severity:', sum(q['sampled'] for q in examples))

    severities = Counter()
    years = Counter()

    n = 100
    updates = [0] * (n + 1)
    for q in examples:
        if q['sampled']:
            severities[q['severity']] += 1
            years[q['published'][:4]] += 1
            updates[min(n, len(q['updates']))] += 1

    groups = Counter()
    for cwe_id, count in cwes.items():
        if cwe_id in CWE_GROUP:
            g = CWE_GROUP[cwe_id]
            groups[g] += count
        else:
            groups['Other'] += count

    for i in range(n):
        updates[i + 1] += updates[i]

    print(updates)
    print(cwes)
    print(groups)
    print(severities)
    print(years)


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
