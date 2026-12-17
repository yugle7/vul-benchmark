### Проверка бенчмарка и отбора кандидатов

`examples` - подозрительные примеры: pre-release, исправленный релиз ещё уязвим, больше 16 изменённых файлов, фикс вне файлов коммитов из ссылок advisory

`candidates` - полнота и точность отбора кандидатов на парах q → r: по функциям, попарно и по CWE; кэш в `$DATA_DIR/cache/eval`

`random_related` - отбор кандидатов на случайных парах; `--mock` - на поддельных данных, без сети и LLM

`classifier` - дописывает в таблицу классификатора (`donor_ghsa_id,target_ghsa_id,cwe_id,is_vulnerable,confidence`) столбцы `functions` - число функций в уязвимом релизе target, `ast_patterns`, `str_patterns`, `snippets`, `semgrep_tbank`, `semgrep_community` - кандидатов каждого метода, `preliminary_candidates` и `candidates` - кандидатов до LLM и после; LLM вызывается только при `confidence > 0.5`, заполненные строки пропускаются

```bash
python check/examples.py
python check/candidates.py
python check/random_related.py --mock
python check/classifier.py table.csv
```
