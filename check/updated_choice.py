from check.utils import get_updated_results, plt, get_updated_keys, get_recalls, save_png, save_csv
from tools.utils import load_examples


def run_all(language):
    examples = load_examples(language)

    plt.figure()

    plt.xlabel('fpr')
    plt.ylabel('recall')
    plt.title('Полнота отбора по измененным функциям от доли ложных срабатываний')

    dst = []

    TP = [0] * 101
    FP = [0] * 101

    keys = get_updated_keys(examples)
    for q in examples:
        for (left, right, state), s in get_updated_results(q, keys):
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

    plt.plot(fpr, recall, '-', linewidth=2)
    dst.append(get_recalls({'T': T, 'F': F}, fpr, recall))

    save_png('updated_choice')
    save_csv('updated_choice', dst)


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
