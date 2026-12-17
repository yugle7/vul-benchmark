from apply import str_pattern, ast_pattern, snippet, question, rules, api_question
from tools.utils import load_snippets


def run_all(language):
    ast_pattern.run_all(language)
    str_pattern.run_all(language)
    snippet.run_all(language)
    rules.run_all(language, 'tbank')
    rules.run_all(language, 'community')

    question.run_all(language)


def run_one(example, project, commit):
    snippets = load_snippets(project, commit)
    print('snippets:', len(snippets))

    keys = set()
    for candidates in [
        ast_pattern.run_one(example, snippets),
        str_pattern.run_one(example, snippets),
        snippet.run_one(example, snippets),
        rules.run_one(example, project, commit, 'tbank'),
        rules.run_one(example, project, commit, 'community'),
    ]:
        keys.update(candidates)

    print('preliminary candidates:', len(keys))
    return api_question.run_one(example, {key: snippets[key] for key in keys})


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
