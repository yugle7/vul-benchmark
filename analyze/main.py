from analyze import fixed, str_pattern, ast_pattern, snippet, related
from tools.const import print_time


def run_all(language):
    fixed.run_all(language)
    related.run_all(language)

    str_pattern.run_all(language)
    ast_pattern.run_all(language)
    snippet.run_all(language)


@print_time
def run_one(example):
    fixed.run_one(example)

    str_pattern.run_one(example)
    ast_pattern.run_one(example)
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
