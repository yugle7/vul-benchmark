# vul-benchmark

Пайплайн для сбора бенчмарка уязвимостей и поиска функций-кандидатов, в которых может быть уязвимость.
На входе — GHSA/CVE с исправляющими коммитами, на выходе — функции проверяемого проекта, отобранные несколькими методами.

## Пайплайн

| Этап       | Что делает                                                                                                                                      | Куда пишет                                                           |
|------------|-------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| `upload`   | Скачивает GHSA, находит исправляющие коммиты, добавляет язык, ветку и размер проекта                                                            | `$DATA_DIR/src/{ecosystem}`, `$DATA_DIR/res/{language}`              |
| `prepare`  | Клонирует коммиты, извлекает функции с контекстом, сопоставляет версии до и после исправления                                                   | `$DATA_DIR/git/src`, `$DATA_DIR/git/dst`, `$DATA_DIR/res/{language}` |
| `analyze`  | LLM определяет, какие изменения действительно исправляют уязвимость, и ищет похожие уязвимости; отдельные модули генерируют паттерны и сниппеты | `$DATA_DIR/res/{language}`                                           |
| `validate` | Отбрасывает слишком общие и ненадёжные паттерны, сниппеты и связи похожести                                                                     | `$DATA_DIR/res/{language}`                                           |
| `apply`    | Ищет функции-кандидаты                                                                                                                          | `$DATA_DIR/dst/{language}/{method}`                                  |
| `check`    | Считает recall и FPR отбора (экспериментально)                                                                                                  | `*.png`, `*.csv`                                                     |

`main.py` последовательно запускает `upload`, `prepare`, `analyze`, `validate` и `apply`; `check` запускается отдельно.
В `analyze/main.py` включены `fixed` и `related`; `str_pattern`, `ast_pattern` и `snippet` запускаются отдельно.

## Отбор кандидатов

Для уязвимости A берутся похожие уязвимости B. Описания, паттерны и сниппеты B применяются к функциям проекта A в состояниях `before` и `after` (`before` — до исправления, `after` — после); найденные функции сохраняются как кандидаты. Кандидат — не подтверждённая уязвимость, а функция для дальнейшей проверки.

`apply.run_one` проверяет проект на уязвимость

| Метод          | Как ищет                                                                     |
|----------------|------------------------------------------------------------------------------|
| `classify`     | CodeBERT-классификатор                                                       |
| `question`     | локальная LLM (vLLM), отвечает `VULNERABLE` / `NOT_VULNERABLE` / `UNCERTAIN` |
| `api_question` | то же через внешний API                                                      |
| `str_pattern`  | регулярные выражения по коду функций                                         |
| `ast_pattern`  | регулярные выражения по AST (Java)                                           |
| `similarity`   | эмбеддинги UniXcoder и семантическая близость                                |
| `rules`        | Semgrep с набором правил `data/rules/tbank`                                  |

В `apply/main.py` запускаются `ast_pattern`, `str_pattern`, `similarity`, `classify` и `question`; `rules` и `api_question` — отдельно. Каждый метод пишет свой каталог; результаты автоматически не объединяются.

`run_all` сохраняет результат каждого примера в поле `results`:

```json
{
  "results": [
    {
      "id": "идентификатор уязвимости или проекта",
      "state": "before|after",
      "method": "str_pattern",
      "candidates": []
    }
  ]
}
```

## Данные

```text
$DATA_DIR/
├── src/{ecosystem}/                 # сырые GHSA-записи
├── res/{language}/{stage}/          # промежуточные выборки
├── git/src/{project}/{commit}/      # код проекта на коммит
├── git/dst/{project}/{commit}/{key}/  # функции
│   ├── snippet.txt
│   ├── context.txt
│   └── place.json
└── dst/{language}/{method}/         # результаты отбора
```

Этапы в `res`: `language,branch` → `changes,commit` → `reachable,before,after` → `files_count,lines_count` → `updates` → `context,snippet` → `fixed` → `related`; далее — сгенерированные `str_patterns`, `ast_patterns` и `snippets`.

Ключ функции — `CityHash64("{path}:{scopes}.{name}({inputs})->{output}")`.

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Настройки задаются в `tools/const.py`: каталоги, лимиты, LLM (`API_URL`, `MODEL`, `VERIFY_SSL`) и эмбеддинги (`EMBED_*`). В `.env` — только токены и ключи: `API_KEY` берётся из `TGPT_API_KEY` или `OPENROUTER_API_KEY`.

Вне внутренней сети (например, на Mac) TGPT недоступен, а каталог `/embed` в корне не создать, поэтому в `tools/const.py` вместо первого блока включается закомментированный второй: OpenRouter и локальный каталог модели эмбеддингов. На Mac с 16 ГБ памяти eager attention при батче 32 требует больше 7,5 ГБ MPS и уводит машину в своп, поэтому там sdpa, float16 и батч 8 (косинусы расходятся с bf16+eager не больше чем на 0,02, скорость ~8 функций/с против ~4). Потолок памяти MPS читает сам PyTorch, он задаётся в `.env`:

```bash
PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.6    # потолок памяти MPS (~7 ГБ): ошибка out of memory вместо свопа
PYTORCH_MPS_LOW_WATERMARK_RATIO=0.5     # должен быть не больше HIGH
```

Модель эмбеддингов `jinaai/jina-code-embeddings-0.5b` (~1 ГБ):

```bash
python -c "from huggingface_hub import snapshot_download; snapshot_download('jinaai/jina-code-embeddings-0.5b', local_dir='/path/to/data/embed')"
```

Ответы LLM кэшируются в `$DATA_DIR/cache/llm` по модели и промпту, поэтому повторный прогон `analyze` бесплатен; `apply.api_question` не кэшируется.

```bash
python main.py --language java          # полный пайплайн
python -m apply.main --language java    # все включённые методы
python -m validate.main --language java
```

Остальные методы отбора запускаются как `python -m apply.<method> --language java`.

Для `question` нужен запущенный `vllm_server.py`.

## Проверка проекта

Один проект проверяется на одну уязвимость в два шага:

1. `main.run_one(example)` готовит `example`: загружает метаданные проекта, коммиты до/после исправления, извлекает функции, генерирует и валидирует паттерны и сниппеты.
2. `prepare.context.upload(project, commit, language)` скачивает и разбирает проверяемый проект, если его нет локально, а `apply.main.run_one(example, project, commit)` применяет к нему паттерны, сниппеты, правила и LLM.

Пример входного `example` — в `tests/test_run_one.py` (`MainScenarioTest`).

```python
import main
from apply import main as apply
from prepare.context import upload

example = {...}
example = main.run_one(example)

project = "jenkinsci/semantic-versioning-plugin"
commit = "647ed2e32acf543c2865c654a0287c73efea0bf3"

upload(project, commit, example["language"])
results = apply.run_one(example, project, commit)
```

Требования:

- `.env` с `DATA_DIR`, `GITHUB_TOKEN` и доступами к LLM;
- для `question` — запущенный `vllm_server.py`;
- если проект уже есть в `$DATA_DIR/git/src/{project}/{commit}`, скачивание пропускается; функции при необходимости извлекаются автоматически.

`apply.run_one` возвращает список результатов методов: `ast_pattern`, `str_pattern`, `snippet`, `rules` (tbank и community), `classify`, `question`.

Тесты:

```bash
python -m unittest discover -v
```

Recall и точность отбора кандидатов на парах q → r с известным ответом — функциями, которые изменил фикс r:

```bash
python check/candidates.py --language python
```

Эмбеддинги, находки semgrep и ответы LLM кэшируются в `$DATA_DIR/cache/eval`: повторный запуск платит только за новые промпты.

## Ограничения

- Подготовка данных и извлечение функций реализованы для Java и Python.
- AST-поиск и CodeBERT-классификатор ориентированы на Java.
- Текущий бенчмарк собран по Java; подробности — в `doc/`.

## Структура

- `upload/`, `prepare/`, `analyze/`, `validate/`, `apply/` — этапы пайплайна;
- `check/` — проверка бенчмарка и отбора кандидатов;
- `classify/` — отдельный эксперимент с Semgrep, в пайплайн не входит;
- `prompt/` — промпты и клиенты LLM;
- `tools/` — GitHub, клонирование, извлечение функций, пути;
- `data/rules/` — правила Semgrep;
- `doc/` — отчёты и результаты экспериментов.
