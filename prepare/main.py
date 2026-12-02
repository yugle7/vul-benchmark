from prepare import changes, clone, context, snippet, updates, reachable


def run_all(language):
    changes.run_all(language)
    reachable.run_all(language)
    clone.run_all(language)
    context.run_all(language)
    updates.run_all(language)
    snippet.run_all(language)


def run_one(example):
    changes.run_one(example)
    reachable.run_one(example)
    clone.run_one(example)
    context.run_one(example)
    updates.run_one(example)
    snippet.run_one(example)


if __name__ == '__main__':
    import argparse

    args = argparse.ArgumentParser()

    args.add_argument(
        "--language",
        type=str,
        default="python"
    )

    args = args.parse_args()
    run_all(args.language)
