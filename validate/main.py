from validate import str_pattern, snippet, related, ast_pattern


def run_all(language):
    related.run_all(language)

    ast_pattern.run_all(language)
    str_pattern.run_all(language)
    snippet.run_all(language)


def run_one(example):
    ast_pattern.run_one(example)
    str_pattern.run_one(example)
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
