### Проверка бенчмарка и отбора кандидатов

`examples` - подозрительные примеры: pre-release, исправленный релиз ещё уязвим, больше 16 изменённых файлов, фикс вне файлов коммитов из ссылок advisory

`candidates` - полнота и точность отбора кандидатов на парах q → r: по функциям, попарно и по CWE; кэш в `$DATA_DIR/cache/eval`

`random_related` - отбор кандидатов на случайных парах; `--mock` - на поддельных данных, без сети и LLM

`classifier` - берёт таблицу классификатора `data/{language}/src.csv` (`example_id,id,state,cwe_id,is_vulnerable,confidence`: donor, target, релиз target) и пишет её в `data/{language}/dst.csv` со столбцами `functions` - число функций target в релизе `state`, `ast_patterns`, `str_patterns`, `snippets`, `rules/tbank`, `rules/community` - кандидатов каждого метода, `preliminary_candidates` и `candidates` - кандидатов до LLM и после, `time` - секунды на строку, `prompt_tokens` и `completion_tokens` - токены, потраченные на строку; паттерны и сниппеты donor вычисляются заново (`analyze` + `validate`, ответы LLM кэшируются в `$DATA_DIR/cache/llm`); строки с `confidence` < 0.5 пропускаются; если `dst.csv` уже есть, продолжает с него

```bash
python check/examples.py
python check/candidates.py
python check/random_related.py --mock
python check/classifier.py --language java
```
