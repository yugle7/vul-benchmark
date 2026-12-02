from check.utils import get_results, save_png, plt
from tools.const import TOP_CWES
from tools.utils import load_examples


def run_all(language):
    examples = load_examples(language)
    plt.figure()

    plt.xlabel('fpr')
    plt.ylabel('recall')
    plt.title('Полнота отбора от доли ложных срабатываний по CWE')

    for cwe_id in TOP_CWES:

        TP = [0] * 101
        FP = [0] * 101

        for q in examples:
            if cwe_id not in q['cwe_ids']:
                continue
            for (left, right, state), s in get_results(q):
                if state == 'after':
                    FP[s] += 1
                else:
                    TP[s] += 1

        T = sum(TP)
        F = sum(FP)
        if not T:
            continue

        recall = []
        fpr = []

        fp = tp = 0
        for score in range(100, 0, -1):
            fp += FP[score]
            tp += TP[score]
            recall.append(tp / T)
            fpr.append(fp / F)

        plt.plot(fpr, recall, '-', linewidth=2, label=cwe_id)

    plt.legend()
    save_png('cwe_choice')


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
