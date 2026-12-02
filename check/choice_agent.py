from check.utils import get_results, plt, get_recalls, save_png, save_csv, get_paths, get_answers, LABELS
from tools.utils import load_examples


def run_all(language):
    examples = load_examples(language)

    plt.figure()

    plt.xlabel('fpr')
    plt.ylabel('recall')
    plt.title('Полнота агента после отбора от доли ложных срабатываний')

    dst = []

    for key, label in LABELS.items():
        paths = get_paths(examples, key)

        TP = [0] * 101
        FP = [0] * 101
        TN = [0] * 101
        FN = [0] * 101

        for q in examples:
            a = get_answers(q, paths, key)
            for k, s in get_results(q):
                if k in a:
                    left, right, state = k
                    if state == 'before':
                        if a[k] == 2:
                            TP[s] += 1
                        elif a[k] == 0:
                            FN[s] += 1
                    elif a[k]:
                        FP[s] += 1
                    else:
                        TN[s] += 1

        T = sum(TP) + sum(FN)
        P = sum(FP) + sum(TP)

        recall = []
        fpr = []

        tp = fp = tn = fn = 0

        for s in range(100, 0, -1):
            fp += FP[s]
            tp += TP[s]
            tn += TN[s]
            fn += FN[s]
            recall.append(tp / T)
            fpr.append(fp / P)

        plt.plot(fpr, recall, '-', linewidth=2, label=label)
        dst.append(get_recalls({'label': label, 'T': T, 'P': P}, fpr, recall))

    title = 'choice_agent'
    plt.legend()

    save_png(title)
    save_csv(title, dst)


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
