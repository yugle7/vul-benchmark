from check.utils import get_results, get_answers, plt, save_csv, get_recalls, save_png, get_paths
from tools.const import TOP_CWES
from tools.utils import load_examples


def run_all(language, key):
    examples = load_examples(language)

    paths = get_paths(examples, key) if key else {}

    plt.figure()

    plt.xlabel('fpr')
    plt.ylabel('recall')
    plt.title('Полнота агента после отбора от доли ложных срабатываний по CWE')

    dst = []

    for cwe_id in TOP_CWES:
        TP = [0] * 101
        FP = [0] * 101

        for q in examples:
            if cwe_id not in q['cwe_ids']:
                continue
            a = get_answers(q, paths, key)
            for k, s in get_results(q):
                if k in a:
                    s = s if a[k] else 0
                    left, right, state = k
                    if state == 'after':
                        FP[s] += 1
                    else:
                        TP[s] += 1

        T = sum(TP)
        F = sum(FP)

        recall = []
        fpr = []

        fp = tp = 0
        for score in range(100, 0, -1):
            fp += FP[score]
            tp += TP[score]
            recall.append(tp / T)
            fpr.append(fp / F)

        plt.plot(fpr, recall, '-', linewidth=2, label=cwe_id)
        dst.append(get_recalls({'cwe_id': cwe_id, 'T': T, 'F': F}, fpr, recall))

    plt.legend()
    save_csv('cwe_choice_agent', dst)
    save_png('cwe_choice_agent')


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="java"
    )

    args = args.parse_args()
    run_all(args.language, 'id')
