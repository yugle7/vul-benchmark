from upload import main as upload
from prepare import main as prepare
from analyze import main as analyze
from validate import main as validate
from apply import main as apply


def run_all(language):
    upload.run_all(language)
    prepare.run_all(language)
    analyze.run_all(language)
    validate.run_all(language)
    apply.run_all(language)


def run_one(example: dict):
    upload.run_one(example)
    prepare.run_one(example)
    analyze.run_one(example)
    validate.run_one(example)
    return example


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
