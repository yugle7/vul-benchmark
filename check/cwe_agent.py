from check.utils import get_answers, save_csv, get_paths, LABELS
from tools.const import TOP_CWES
from tools.utils import load_examples


def run_all(language):
    examples = load_examples(language)

    dst = []

    for key, label in LABELS.items():
        paths = get_paths(examples, key)

        for cwe_id in TOP_CWES:
            tp = fp = tn = fn = 0

            for q in examples:
                if cwe_id not in q['cwe_ids']:
                    continue
                a = get_answers(q, paths, key)
                for k, s in a.items():
                    left, right, state = k
                    if state == 'before':
                        if s == 2:
                            tp += 1
                        else:
                            fn += 1
                    elif s:
                        fp += 1
                    else:
                        tn += 1

            T = tp + fn
            F = fp + tn

            f1 = round(200 * tp / (2 * tp + fp + fn), 1)
            precision = round(100 * tp / (tp + fp), 1)
            recall = round(100 * tp / (tp + fn), 1)

            dst.append({
                'label': label,
                'cwe_id': cwe_id,
                'T': T, 'F': F,
                'tp': tp, 'fp': fp, 'tn': tn, 'fn': fn,
                'f1': f1, 'precision': precision, 'recall': recall
            })

    save_csv('cwe_agent', dst)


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
