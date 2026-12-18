# Vulnerability Benchmark Pipeline: Client Report

Dec 9, 2026

## Summary

The pipeline turns security advisories with fix commits into a vulnerability benchmark, then flags candidate vulnerable functions in other projects. On the full benchmark the combined methods reach recall 0.796 at a false-positive rate (FPR) of 0.504; a final LLM filter changes that to 0.602 and 0.405.

The latest iteration made the LLM stages cheaper and safer to rerun:

- **Cheaper calls.** Prompts are 5-24% shorter per call, answers are cached on disk (a rerun sends no requests) and requests run in parallel.
- **Python fix.** AST patterns for Python were checked against Java-style trees and all failed validation; they are now checked correctly.
- **Quality gates.** Validation now also rejects patterns that merely copy their example, and checks examples with a single fix, which it used to skip.
- **Open item.** The quality of the regenerated patterns and snippets is not yet measured against the previous prompts [TBD].

## Pipeline

Five stages run in sequence; a sixth, `check`, scores the result separately.

| Stage | What it does | Output |
| --- | --- | --- |
| upload | Downloads GitHub advisories, finds the fix commits, adds language, branch and project size | Advisory records per language |
| prepare | Clones commits, extracts functions with their callers and callees, pairs each function before and after the fix | Functions per commit |
| analyze | An LLM decides which changes truly fix the vulnerability, finds related vulnerabilities, and generates regex patterns, AST patterns and code snippets | Labelled updates, patterns, snippets |
| validate | Drops patterns, snippets and links that are too general or unreliable | Validated patterns, snippets, links |
| apply | Searches target projects for candidate functions | Candidates per method |
| check | Computes recall and false-positive rate of the selection (experimental) | CSV files and charts |

Candidates are found by six methods: regex over code, regex over the AST (Java and Python), embedding similarity (UniXcoder), a CodeBERT classifier, an LLM question, and Semgrep rules. A candidate is a function for further review, not a confirmed vulnerability.

## Volumes by stage

Each stage narrows the data. The benchmark covers 77 CWE classes and 3,354 vulnerabilities; the full evaluation has 2,982 positive and 2,984 negative cases. Stage counts below come from the latest run [TBD].

| Stage | Input | Output | Dropped |
| --- | --- | --- | --- |
| upload | [TBD] advisories | [TBD] advisories with fix commits | [TBD] |
| prepare | [TBD] fix commits | [TBD] function pairs (before and after) | [TBD] |
| analyze: fix detection | [TBD] changed functions | [TBD] judged to fix the vulnerability | [TBD] test-only skipped |
| analyze: generation | [TBD] confirmed fixes | [TBD] regex patterns, [TBD] AST patterns, [TBD] snippets | none |
| validate | [TBD] generated items | [TBD] kept | [TBD] too general, [TBD] too specific, [TBD] invalid |
| apply | [TBD] project pairs | [TBD] candidate functions | none |

## Quality

Combined methods reach recall 0.796 at FPR 0.504 when any candidate counts as a hit; requiring the right CWE family lowers recall to 0.440 at FPR 0.256.

| Run | Matching rule | Recall | FPR | TP / FN / TN / FP |
| --- | --- | --- | --- | --- |
| Combined methods | any candidate | 0.796 | 0.504 | 2,373 / 609 / 1,481 / 1,503 |
| Combined methods + LLM filter (qwen3.6-35b) | any candidate | 0.602 | 0.405 | 1,795 / 1,185 / 1,775 / 1,210 |
| Combined methods, 77 CWE classes | same CWE family | 0.440 | 0.256 | 1,476 / 1,878 / 3,342 / 1,151 |
| Semgrep rules | any class | 0.462 | 0.430 | - |
| Semgrep rules | same CWE family | 0.134 | 0.126 | - |
| Semgrep rules | exact CWE | 0.019 | 0.016 | - |

![Combined methods lead in 5 of 10 CWE families, Semgrep community rules in 5](client_report_family_recall.png)

*Source: recorded per-family candidate-selection results, 10 CWE families.* This is recall only; false-positive rate by family is not recorded.

**Deep-analysis agent.** On the selected candidates the agent classifies with precision 45.6% and recall 26.4%; when it must also name the vulnerable function, precision is 36.0% and recall 19.4%.

| Mode | Positives | Negatives | TP | FP | TN | FN | Precision, % | Recall, % | F1, % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Classification only | 587 | 647 | 155 | 185 | 462 | 432 | 45.6 | 26.4 | 33.4 |
| With localization | 536 | 647 | 104 | 185 | 462 | 432 | 36.0 | 19.4 | 25.2 |
| Exact localization | 454 | 647 | 22 | 185 | 462 | 432 | 10.6 | 4.8 | 6.7 |

**Generated patterns and snippets.** Their quality is measured on the same advisories with the previous prompts and the new ones side by side [TBD].

Precision of kept items on a labelled sample (placeholder; the online report holds this as a chart):

| Artifact | Previous prompt | New prompt |
| --- | --- | --- |
| Fix detection | [TBD] | [TBD] |
| Related links | [TBD] | [TBD] |
| Regex patterns | [TBD] | [TBD] |
| AST patterns | [TBD] | [TBD] |
| Snippets | [TBD] | [TBD] |

## Efficiency and cost

Prompts now carry 5-24% fewer tokens per call, and a rerun of the LLM stages sends no requests at all.

![Prompts are 5-24% shorter per call](client_report_prompt_tokens.png)

*Source: measured token counts, 5 pipeline prompts, real advisories.*

- **Cache.** On a 150-advisory sample the first run sent one request per distinct prompt and the rerun sent none.
- **Parallel calls.** Eight workers give byte-identical output to one worker.
- **Test files.** Changes that touch only test files are skipped before the LLM call.
- **Token saving.** About 11% of prompt tokens across the pipeline, estimated from tokenizer counts.

Run time of the selection methods, as recorded:

| Method | Run time | Volume |
| --- | --- | --- |
| Regex over code | 12 h 25 min | 1,740 project pairs |
| Regex over AST | 19 h 13 min | 1,829 project pairs |
| Embedding search | 28 h 41 min | 1,766 project pairs |
| Semgrep, bank rules | 10 h 43 min | 1,082 projects |
| Semgrep, community rules | 11 h 31 min | 1,082 projects |
| LLM filter (qwen3.6-35b) | 37 h 43 min | 92,422 functions |

| Cost of a full run | Value |
| --- | --- |
| LLM requests | [TBD] |
| Prompt tokens | [TBD] |
| LLM spend | [TBD] |

## Limitations and next steps

The results above are a first measurement; five points limit how far they can be read.

- **New prompts are untested for quality.** Their size is measured, their answers are not. A side-by-side run on about 150 fix judgements and 150 related pairs needs roughly 0.8 million tokens.
- **Quality gate limits are provisional.** They were set from one real LLM answer and should be re-tuned on a full run.
- **Python results need a rerun.** AST validation results stored before the fix are wrong for Python.
- **Baselines are not like for like.** Semgrep and the combined methods ran on different task subsets, and two further Semgrep runs (recall 0.772 and 0.749) need their definitions confirmed.
- **Recall by family has no FPR.** Per-family false-positive rates are not recorded [TBD].

Next steps: run the side-by-side prompt comparison, fill the stage volumes and cost figures above, and rerun validation for Python.
