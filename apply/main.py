from apply import str_pattern, ast_pattern, snippet, classify, question, rules, api_question
from apply.rules import get_keys
from tools.utils import load_snippets


def run_all(language):
    ast_pattern.run_all(language)
    str_pattern.run_all(language)
    snippet.run_all(language)

    classify.run_all(language)
    question.run_all(language)


def run_one(example, project, commit):
    snippets = load_snippets(project, commit)
    keys = get_keys(project, commit)

    print('snippets:', len(snippets))
    dst = set()
    for candidates in [
        ast_pattern.run_one(example, snippets),
        str_pattern.run_one(example, snippets),
        snippet.run_one(example, snippets),
        rules.run_one('tbank', keys, project, commit),
        rules.run_one('community', keys, project, commit),
        # classify.run_one(snippets),
    ]:
        dst.update(candidates)

    # print('preliminary candidates:', len(dst))
    # snippets = {key: snippets[key] for key in dst if key in snippets}
    # return api_question.run_one(example, snippets)
    return len(dst) > 0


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
