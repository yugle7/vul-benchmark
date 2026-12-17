### Фильтрация кандидатов

`question` - проверка кандидатов локальной моделью (vLLM) с помощью промпта; в `run_all` - по `results.csv` всех методов, результат в `related/results.csv`

`api_question` - то же через внешний API, используется в `run_one`

`str_pattern` - поиск кандидатов по регуляркам по коду

`ast_pattern` - поиск кандидатов по регуляркам по AST кода

`snippet` - поиск кандидатов по семантической близости к уязвимому коду

`rules` - поиск кандидатов правилами semgrep (`data/rules/tbank`, `data/rules/community`) с тем же CWE, что у уязвимости

`run_all` - все методы по парам из `related`: каждый пишет `results.csv` в свою папку (r, q, project, commit, state, key, confidence)

`run_one` - проверка одного проекта на одну уязвимость (раздел `Проверка проекта` в README)
