## Куда встроить

Схема:

```text
получение описания от безопасника
        ↓
подготовка example          ← main.run_one(example)
        ↓
список проверяемых проектов
        ↓
find_candidates для каждого проекта/коммита   ← run_one.find_candidates
        ↓
объединение/дедупликация кандидатов
        ↓
дорогой агент анализа уязвимости
```

Точки вставки:

1. **Сразу после intake-задачи**, где описание безопасника сохранено и нормализовано: вызывать `main.run_one(example)`. Это одна задача на одну уязвимость.
2. **После подготовки `example` и получения списка проектов**: вызывать `run_one.find_candidates(example, project, commit)` один раз на каждый проект/коммит. Это удобно делать через dynamic task mapping.
3. **Перед запуском дорогого агента**: сначала объединить результаты методов `find_candidates`, убрать дубликаты по `key`, затем передавать кандидатов агенту.

Схема DAG:

```python
@task
def prepare(description: dict) -> str:
    example = main.run_one(description)
    return save_json(example)  # возвращаем путь/ключ, не весь example


@task
def find(example_path: str, project: str, commit: str) -> str:
    example = load_json(example_path)
    results = run_one.find_candidates(example, project, commit)
    return save_json(results)


prepared = prepare(description)
found = find.expand(
    example_path=prepared,
    project=["jenkinsci/semantic-versioning-plugin", ...],
    commit=["647ed2e...", ...],
)
```

Если проектов много, лучше возвращать из `prepare` не сам `example`, а ссылку на него, а в `find` загружать `example` по этой ссылке.

## Как Airflow передаёт данные между узлами

Граф (`>>`, `@task`-зависимости) задаёт **только порядок**. Данные сами по себе по рёбрам не передаются.

Есть два механизма:

### 1. XCom

TaskFlow автоматически кладёт возвращаемое значение задачи в XCom:

```python
@task
def produce():
    return {"example_id": "GHSA-..."}

@task
def consume(value):
    ...
```

XCom подходит для **небольших метаданных**: id, путь, commit, project, счётчики, статус. Не стоит передавать через XCom весь `example` с паттернами и сниппетами или список всех кандидатов: это раздувает БД Airflow и может упереться в лимиты backend-а.

Для больших данных используйте XCom как ссылку:

```python
{"example_path": "s3://bucket/vulns/GHSA-.../example.json"}
```

Либо настройте custom XCom backend (например, S3/GCS), но даже тогда лучше явно передавать URI.

### 2. Внешнее хранилище

Практичная схема для ваших функций:

```text
$DATA_DIR/artifacts/{vuln_id}/example.json
$DATA_DIR/artifacts/{vuln_id}/{project}/{commit}/candidates.json
```

или S3/MinIO/Postgres, если воркеры не имеют общего диска.

Задачи тогда возвращают только пути:

```python
return f"artifacts/{vuln_id}/example.json"
```

## Важные нюансы для этих функций

- `main.run_one` и `find_candidates` пишут в `$DATA_DIR` (`git/src`, `git/dst`, `res`, `tmp`). Все Airflow-воркеры должны видеть этот каталог, иначе каждый воркер будет скачивать проект заново.
- `find_candidates` сам клонирует проект и извлекает функции, если их нет. Это удобно, но требует `git`, `GITHUB_TOKEN` и доступа к GitHub с воркера.
- `main.run_one` требует LLM-доступы и `prepare/analyze`-пайплайн; `find_candidates` дополнительно запускает CodeBERT, эмбеддинги, Semgrep и `question` (для `question` нужен `vllm_server.py` или внешний LLM).
- Результат `find_candidates` — список результатов методов, а не объединённый список функций. Сохраняйте его в JSON и добавляйте отдельную задачу агрегации перед агентом.
- Для одного `project/commit` не запускайте несколько одинаковых mapped-задач параллельно: они используют общие пути `$DATA_DIR/tmp/{project}/{commit}` и `$DATA_DIR/git/...`.
- Если проектов сотни/тысячи, dynamic mapping создаст много task instances. Тогда лучше батчить проекты или запускать отдельный sub-DAG на проект.

Итог: `main.run_one` — одна задача после получения описания; `find_candidates` — mapped-задача на каждый проект; между ними передавайте не сами данные, а `example_path`/URI через XCom, а крупные JSON храните в `$DATA_DIR` или объектном хранилище.