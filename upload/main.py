from upload import examples, github, advisories


def run_all(language):
    advisories.run_all(language)
    github.run_all(language)
    examples.run_all(language)


def run_one(example):
    examples.run_one(example)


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
