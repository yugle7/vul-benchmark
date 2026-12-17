### Проверка бенчмарка и отбора кандидатов

`examples` - подозрительные примеры: pre-release, исправленный релиз ещё уязвим, больше 16 изменённых файлов, фикс вне файлов коммитов из ссылок advisory

`candidates` - полнота и точность отбора кандидатов на парах q → r: по функциям, попарно и по CWE; кэш в `$DATA_DIR/cache/eval`

`random_related` - отбор кандидатов на случайных парах; `--mock` - на поддельных данных, без сети и LLM

`classifier` - дописывает в таблицу классификатора (`r_id,q_id,state,cwe_id,is_vulnerable,confidence`) столбцы `functions` - число функций target в релизе `state`, `ast_patterns`, `str_patterns`, `snippets`, `rules/tbank`, `rules/community` - кандидатов каждого метода, `preliminary_candidates` и `candidates` - кандидатов до LLM и после; паттерны и сниппеты donor вычисляются заново (`analyze` + `validate`, ответы LLM кэшируются в `$DATA_DIR/cache/llm`); строки с `confidence` < 0.5 и уже заполненные пропускаются

```bash
python check/examples.py
python check/candidates.py
python check/random_related.py --mock
python check/classifier.py table.csv
```
