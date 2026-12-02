from datetime import datetime

from airflow.sdk import dag, task

import main
from run_one import find_candidates


@dag(
    dag_id="prepare",
    start_date=datetime.now(),
    schedule=None,
    catchup=False
)
def pipeline():
    example = {}

    @task
    def run_prepare() -> dict:
        return main.run_one(example)

    @task
    def run_find_candidates(example, project, commit) -> dict:
        return find_candidates(example, project, commit)

    example = run_prepare()
    for project, commit in []:
        results = run_find_candidates(example, project, commit)


pipeline()
