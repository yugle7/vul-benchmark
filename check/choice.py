from check.utils import get_updated_keys, plt, get_recalls, save_png, save_csv, get_outputs
from tools.const import DATA_DIR
from tools.utils import load_examples


def run_all(language):
    examples = load_examples(f'{DATA_DIR}/res/{language}/updates')

    keys = get_updated_keys(examples)
    plt.figure()

    plt.xlabel('fpr')
    plt.ylabel('recall')
    plt.title('Полнота отбора от доли ложных срабатываний')

    dst = []

    for method in ['ast_pattern', 'str_pattern', 'snippet', 'all']:
        TP = [0] * 101
        FP = [0] * 101

        f = 0
        for q in examples:
            for k, out in get_outputs(q, method):
                left, right, state = k

                if out:
                    f += q[state]['files_count']
                    if state == 'after':
                        for s in out.values():
                            FP[s] += 1
                    elif any(k in keys for k in out.keys()):
                        TP[max(out.values())] += 1

                elif state == 'before':
                    TP[0] += 1

        for score in range(100, 1, -1):
            FP[score - 1] += FP[score]
            TP[score - 1] += TP[score]

        t = TP[0] + TP[1]

        fpr = [fp / f for fp in FP[1:]]
        recall = [tp / t for tp in TP[1:]]

        plt.plot(fpr, recall, '-', linewidth=2, label=method)
        dst.append(get_recalls({'method': method, 'T': t, 'F': f}, fpr, recall))

    plt.legend()

    save_png('choice')
    save_csv('choice', dst)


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
