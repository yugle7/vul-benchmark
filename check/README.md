### Проверка бенчмарка и отбора кандидатов

`examples` - подозрительные примеры: pre-release, исправленный релиз ещё уязвим, больше 16 изменённых файлов, фикс вне файлов коммитов из ссылок advisory

`candidates` - полнота и точность отбора кандидатов на парах q → r: по функциям, попарно и по CWE; кэш в `$DATA_DIR/cache/eval`

`random_related` - отбор кандидатов на случайных парах; `--mock` - на поддельных данных, без сети и LLM

```bash
python check/examples.py
python check/candidates.py
python check/random_related.py --mock
```
