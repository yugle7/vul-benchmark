from check import updated_choice, agent, choice, choice_agent
from check import cwe_agent, cwe_choice, cwe_choice_agent


def run_all(language):
    for q in [updated_choice, agent, choice, choice_agent, cwe_agent, cwe_choice]:
        q.run_all(language)
    cwe_choice_agent.run_all(language, 'id')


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
