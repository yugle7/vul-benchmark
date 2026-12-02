from check.utils import get_answers, save_csv, get_paths, LABELS
from tools.utils import load_examples


def run_all(language):
    examples = load_examples(language)

    dst = []

    for key, label in LABELS.items():
        paths = get_paths(examples, key)

        tp = fp = tn = fn = 0

        for q in examples:
            a = get_answers(q, paths, key)
            for k, s in a.items():
                left, right, state = k
                if state == 'before':
                    if s == 2:
                        tp += 1
                    elif s == 0:
                        fn += 1
                elif s:
                    fp += 1
                else:
                    tn += 1

        f1 = round(200 * tp / (2 * tp + fp + fn), 1)
        precision = round(100 * tp / (tp + fp), 1)
        recall = round(100 * tp / (tp + fn), 1)

        dst.append({
            'label': label,
            'T': tp + fn, 'F': fp + tn,
            'tp': tp, 'fp': fp, 'tn': tn, 'fn': fn,
            'f1': f1, 'precision': precision, 'recall': recall
        })

    save_csv('agent', dst)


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
