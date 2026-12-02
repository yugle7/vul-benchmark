# Task: Implement a Vulnerable Project Candidate Selection Module

You are a senior software engineer specializing in application security, static code analysis, and LLM-based vulnerability detection.

Your task is to implement two functions that integrate a preliminary vulnerable-project candidate selection module into an existing vulnerability detection pipeline for **Java and Python projects**.

The existing `vul-benchmark` project already contains the necessary implementations and infrastructure for most of the required operations. Your primary objective is to reuse this code rather than implement alternative solutions.

Do not start by writing new code. First inspect the repository, understand its architecture, identify reusable components, and determine how the new functionality should fit into the existing codebase.

## 1. Overall architecture

The vulnerability detection pipeline currently works as follows:

1. A security engineer submits a vulnerability description, a donor project where the vulnerability was discovered, and the vulnerable and fixed versions of the relevant code.
2. An LLM-based agent analyzes each target project to identify potential instances of the vulnerability.

We need to introduce a preliminary candidate selection stage before the expensive LLM-based vulnerability analysis.

The new pipeline should have two stages:

### Stage A: Vulnerability filter preparation

Executed once when a security engineer submits a new vulnerability.

Input:
- Vulnerability description and metadata.
- Donor project repo.
- Vulnerable code (before the fix).
- Fixed code (after the fix).
- Vulnerable project commit
- Fixed (safe) project commit
- An available test corpus of projects for pattern validation.

Output:
- A structured JSON vulnerability filter specification containing detection patterns, their validation results, enablement status, and metadata. Patterns with inconclusive validation must be explicitly marked as such.

### Stage B: Project candidate selection

Executed for every target project before the existing vulnerability detection agent is launched.

Input:
- Target project.
- Vulnerability description and metadata.
- Previously generated JSON filter specification.
- Semgrep rules maintained by the bank (tbank) and the community.

Output:
- A list of candidate functions and, where necessary, file-level candidates that may contain the vulnerability, including their source code, context, matching evidence, and LLM assessment results.

Only the candidates returned by this stage should be passed to the existing, more expensive vulnerability detection agent.

---

# 2. Function 1: Build vulnerability filter specification

Implement a function conceptually equivalent to:

`build_vulnerability_filter_spec(vulnerability_task, donor_project, validation_dataset)`

Adapt the actual signature to the existing architecture and conventions of `vul-benchmark`.

This function must perform the following steps.

## 2.1. Extract modified functions

Analyze the vulnerable and fixed versions of the donor project.

1. Identify modified files and code regions using the existing diff implementation.
2. Extract all functions affected by the changes, including sufficient surrounding context.
3. Support both Java and Python.
4. Preserve the correspondence between functions before and after the fix whenever possible.

The extracted function information should include, where available:

```json
{
      "before": {
        "path": "relative path to file with function",
        "package": "package",
        "scopes": [
          "scopes names"
        ],
        "name": "function name",
        "inputs": [
          "input types"
        ],
        "output": "output type",
        "start": "line function start",
        "end": "line function end",
        "context": "function code with context",
        "snippet": "function code"
      },
      "after": {
        "path": "relative path to file with function",
        "package": "package",
        "scopes": [
          "scopes names"
        ],
        "name": "function name",
        "inputs": [
          "input types"
        ],
        "output": "output type",
        "start": "line function start",
        "end": "line function end",
        "context": "function code with context",
        "snippet": "function code"
      }
    }
```
Reuse the function extraction and diff logic from `vul-benchmark`.

Do not implement a separate parser or AST representation if the project already provides one.

## 2.2. Identify vulnerability-related changes using an LLM

Use an LLM to determine which modified functions are relevant to the vulnerability described by the security engineer.

The analysis must distinguish between:

- **Directly relevant functions:** functions containing the vulnerable implementation or the actual security fix.
- **Supporting functions:** functions involved in the vulnerable behavior or required for the fix, but not directly containing the vulnerability.
- **Unrelated functions:** functions modified for reasons unrelated to the vulnerability.

The LLM should receive:

- Vulnerability description.
- Vulnerable function implementation.
- Fixed function implementation.
- Relevant surrounding context.
- Information about the changes, if available.

Require structured JSON output containing the classification, explanation, and code evidence supporting the decision.

Use the following `change_type` when selecting source functions for pattern generation:
- `security_fix`: fixes the vulnerability, with or without a new guard.
- `guard_introduced`: fixes the vulnerability by adding validation, a check, authorization, constraint, or other guard.
- `logging_only`: only changes logging, tracing, metrics, or diagnostics.
- `refactor`: changes code structure without changing relevant behavior.
- `test`: primarily changes tests, mocks, fixtures, or examples.
- `unrelated`: does not materially affect the vulnerable behavior or its fix.
- `other`: meaningful behavioral change that does not fit the above types.

Do not assume that every changed function is relevant to the vulnerability.

`fixed` must be one of `direct`, `supporting`, or `unrelated`. Use a confidence score in the range from 0 to 1. 

Update the extracted function information with the LLM classification:
```json
{
      "before": {
        "path": "relative path to file with function",
        "package": "package",
        "scopes": [
          "scopes names"
        ],
        "name": "function name",
        "inputs": [
          "input types"
        ],
        "output": "output type",
        "start": "line function start",
        "end": "line function end",
        "context": "function code with context",
        "snippet": "function code"
      },
      "after": {
        "path": "relative path to file with function",
        "package": "package",
        "scopes": [
          "scopes names"
        ],
        "name": "function name",
        "inputs": [
          "input types"
        ],
        "output": "output type",
        "start": "line function start",
        "end": "line function end",
        "context": "function code with context",
        "snippet": "function code"
      },
      "fixed": "supporting",
      "change_type": "security_fix",
      "confidence": 10,
      "reasoning": "LLM reasoning",
      "model": "used LLM name"
    }
```

## 2.3. Generate vulnerability detection patterns

Use the vulnerability description and relevant vulnerable code (before the fix) to generate three types of patterns.

**A. Source code regular expressions**

Generate regular expressions that identify characteristic fragments of vulnerable source code.

Requirements:
- Patterns must be compatible with the regex engine already used by the project.
- Support Java and Python.
- Capture relevant code structures rather than relying exclusively on exact donor-project identifiers.
- Avoid patterns that match generic programming constructs.
- Preserve the relationship between each pattern and its source function.

**B. AST regular expressions**

Generate regular expressions for matching the project's existing simplified AST S-expression representation.

Requirements:
- Reuse the exact S-expression format and normalization logic implemented in `vul-benchmark`.
- Patterns should describe relevant AST structures rather than arbitrary textual fragments.
- Support the language-specific differences between Java and Python.
- Do not introduce another AST serialization format.
- Ensure generated expressions are compatible with the existing matching engine.

**C. Vulnerable code snippets for semantic search**

Generate representative vulnerable code snippets suitable for semantic similarity search.

Requirements:
- Use vulnerable code before the fix as the primary source.
- Include enough context to preserve the relevant behavior.
- Avoid unnecessary boilerplate and project-specific details.
- Generate separate snippets when there are multiple distinct vulnerable implementation patterns.
- Preserve the source function and language associated with each snippet.

Reuse the existing embedding generation and semantic search infrastructure.

The generated patterns must describe the vulnerable implementation, not merely identify the fixed implementation.

Each generated pattern or semantic snippet must have a stable ID, an explicit programming language, references to its source function IDs, and an `enabled` flag. Store its generation confidence (on a 0–1 scale), generation explanation, model name, and validation status.

## 2.4. Validate generated patterns

This is a critical step.

Generated patterns must be evaluated against a test corpus of projects before they can be used in production.

The objective is to avoid overly generic patterns that produce an excessive number of irrelevant matches.

For each pattern:

1. Execute it against the available validation projects using the same matching logic that will be used during candidate selection.
2. Collect the matching projects, files, and functions.
3. Evaluate whether the matches correspond to the intended vulnerability.
4. Calculate available quality metrics, such as:
   - Number of matching projects.
   - Number of matching functions.
   - True positives and false positives.
   - Precision and recall, but only when reliable ground-truth labels are available.
5. Identify patterns that are too generic or otherwise unsuitable.
6. Refine, regenerate, or disable unsuitable patterns when appropriate.

Use the existing benchmark evaluation infrastructure wherever possible.

Important requirements:

- Do not assume that a pattern is valid just because it matches the donor project's vulnerable code.
- Use the vulnerable donor revision as a positive example and the fixed donor revision as a negative example whenever applicable.
- The fixed donor implementation must not be incorrectly identified as vulnerable solely because of a generic pattern.
- Do not label matches in unlabeled projects as false positives. Without reliable ground truth, report match counts and distributions as proxy metrics rather than claiming precision or recall.
- If the available data is insufficient to assess a pattern, mark its validation as `inconclusive` rather than `passed` or `failed`.
- Avoid optimizing patterns only for the donor project.
- Use configurable validation thresholds instead of introducing arbitrary hardcoded values.
- Preserve validation results and rejection reasons.
- Do not silently discard patterns when validation cannot establish their quality.
- If no sufficiently discriminative patterns can be generated, return an explicit status indicating that the filter has limited pattern coverage.

The filter should prioritize recall while maintaining reasonable precision. It is a preliminary selection mechanism, not a definitive vulnerability detector.

## 2.5. Build the JSON specification

Store the generated vulnerability filter as a JSON-serializable structure associated with the original vulnerability task.

The structure should contain:

- Vulnerability metadata.
- Supported programming languages.
- Donor project metadata and vulnerable/fixed revisions, when available.
- Relevant source functions.
- Generated source code regex patterns (with validation results).
- Generated AST S-expression regex patterns (with validation results).
- Semantic search snippets (with validation results).

Suggested conceptual structure:

```json
{
   "CVE": "CVE-2026-1234",
   "CWE": "CWE-123",
   "description": "...",
   "summary": "...",
   "language": "java",
   "project": "...",
   "before": {},
   "after": {},
   "results": []
}
```

This is an illustrative schema, not a requirement to reproduce every field literally.

Adapt it to existing project data models and conventions. Add fields where they are necessary for correct execution, tracing, or debugging.

The JSON must not contain non-serializable objects such as compiled regular expressions, model clients, or runtime AST objects.

---

# 3. Function 2: Select candidate functions in a target project

Implement a function conceptually equivalent to:

`select_project_candidates(project, vulnerability_task, filter_spec)`

Adapt its actual signature to the existing project architecture.

This function is executed for every target project before the existing vulnerability detection agent.

It must perform the following steps.

## 3.1. Extract project functions

Extract all relevant functions from the target project.

Requirements:
- Support Java and Python.
- Extract function source code and surrounding context.
- Preserve file paths, qualified names, and line numbers.
- Reuse the same extraction logic used during filter preparation.
- Ensure that function representations are compatible with the source code and AST patterns generated in Stage A.

Do not extract the same project functions separately for every matching strategy. Extract them once and reuse their representations.

## 3.2. Match source code patterns

Apply all enabled source code regex patterns from the vulnerability filter to the extracted functions.

For each match, record:

```json
{
  "results": [
     {
        "method": "str_pattern",
        "str_pattern": "regex",
        "key": 12356432857621192400
     }
  ]
}
```

We can get a description of the function by `key`. Preserve this existing lookup mechanism and map matches from every strategy to the same function identity. Do not introduce a separate function identification mechanism if `vul-benchmark` already provides one.

Use the existing regex matching infrastructure and avoid unnecessary recompilation of patterns.

## 3.3. Match AST patterns

Apply enabled AST S-expression regex patterns to the corresponding function representations.

Reuse the AST generation and matching implementations from `vul-benchmark`.

```json
{
  "results": [
     {
        "method": "ast_pattern",
        "str_pattern": "regex",
        "key": 12356432857621192400
     }
  ]
}
```

## 3.4. Perform semantic search

Perform semantic similarity search using the vulnerable code snippets stored in the filter specification.

Requirements:
- Reuse the existing embedding model and vector search implementation.
- Search at the function level, using the extracted source code and context.
- Preserve the associated snippet ID.
- Record similarity scores and configurable similarity thresholds.
- Support language-specific retrieval where appropriate.

Do not implement a new vector database, embedding model, or retrieval pipeline.

```json
{
  "results": [
     {
        "method": "snippet",
        "str_pattern": "vulnerable",
        "key": 12356432857621192400
     }
  ]
}
```

## 3.5. Apply Semgrep rules

Run Semgrep using two sources of rules:

1. Internal rules maintained by the bank.
2. Community rules.

Apply the rules relevant to the programming language and vulnerability task.

Requirements:
- Reuse the existing Semgrep execution infrastructure.
- Preserve rule identifiers and rule source.
- Collect matched locations and code fragments.
- Map Semgrep findings to extracted functions using file paths and line ranges.
- Handle findings that cannot be mapped to a function without silently discarding them. Preserve such findings as file-level candidates with the relevant code and context so they can still be assessed by the LLM stages.

Keep bank and community findings distinguishable in the matching evidence.


```json
{
  "results": [
    {
       "method": "semgrep",
       "rules": "community",
       "path": "path to file",
       "cwe_ids": [],
       "lines": [
          207,
          208,
          209
       ],
       "severity": "ERROR",
       "message": "result message"
    }
  ]
}
```

## 3.6. Build the unified candidate pool

Combine the results of all matching strategies:

- Source code regex matches.
- AST regex matches.
- Semantic search matches.
- Bank Semgrep rule matches.
- Community Semgrep rule matches.

**Use the UNION of matching results, not their intersection.**

A function matching only one detection strategy must still be eligible for further analysis.

Deduplicate candidates using stable function identity, preferably a combination of:

- Repository.
- File path.
- Qualified function name.
- Source line range.

For every candidate, aggregate all available evidence.

A single candidate may have evidence from multiple independent detection strategies.

Do not require all strategies to agree before including a candidate.

Use a common candidate/evidence representation internally, while preserving the original `vul-benchmark` result fields (including `method` and `key`). Every match must be traceable to its pattern, snippet, or Semgrep rule and to the corresponding function or file-level candidate.

## 3.7. First LLM filtering stage: small model

Pass the deduplicated candidate pool to a relatively small and inexpensive LLM.

Its task is to estimate whether each candidate may contain the vulnerability described by the security engineer.

Provide the model with:

- Vulnerability description.
- Relevant vulnerable and fixed code examples, where useful.
- Candidate function source code.
- Surrounding context.
- All available matching evidence.

The model should return structured JSON for each candidate, including its candidate ID, classification, confidence (0–1, if available), explanation, and supporting code evidence. Use the classifications `relevant`, `irrelevant`, and `uncertain`.

The small model should be optimized for inexpensive preliminary filtering.

Do not ask it to perform an exhaustive vulnerability investigation.

Prefer retaining uncertain candidates over discarding potentially vulnerable code. Discard a candidate only when it is classified as `irrelevant` and its confidence meets a configurable discard threshold. If confidence is missing or below the threshold, treat the candidate as `uncertain`. Retain `relevant` and `uncertain` candidates for the large-model stage. If the response is invalid, incomplete, or cannot be parsed, retain the affected candidate as `uncertain`.

## 3.8. Second LLM filtering stage: large model

Pass the candidates retained by the small model to a more capable LLM.

Its task is to perform a more careful assessment of whether each candidate is potentially affected by the described vulnerability.

It should receive the same essential context as the small model, including the evidence collected by the matching strategies and the small model's assessment.

The model should return structured JSON for each candidate, including its candidate ID, classification (`relevant`, `irrelevant`, or `uncertain`), confidence (0–1, if available), explanation, and supporting code evidence.

Discard a candidate only when it is classified as `irrelevant` and its confidence meets a configurable discard threshold. If confidence is missing or below the threshold, treat the candidate as `uncertain`. Return both `relevant` and `uncertain` candidates as selected candidates. If the response is invalid, incomplete, or cannot be parsed, retain the affected candidate as `uncertain`.

Preserve the assessment results of both models for traceability.

Do not interpret a candidate's selection as proof that the vulnerability is present. The final decision belongs to the existing vulnerability detection agent.

## 3.9. Return selected candidates

The function should return all candidates that survive the filtering process.

The result should include:
- Target project metadata and vulnerability task ID.
- Selected function-level and file-level candidates, including source code and context.
- Matching evidence from all detection strategies.
- Small- and large-model assessments.
- Filtering statistics, including the number of extracted functions, matches per strategy, unique candidates, and candidates retained after each LLM stage.
- Overall filtering status and any errors or skipped stages.

The result must be directly consumable by the existing vulnerability detection agent. A selected candidate is only a lead for further investigation, not confirmation that the vulnerability is present.

---

# 4. Engineering and failure-handling requirements

- Reuse existing `vul-benchmark` implementations for project processing, diff and function extraction, AST/S-expression generation, regex matching, semantic search, Semgrep, LLM clients, configuration, and logging wherever available.
- Do not introduce duplicate parsers, AST formats, embedding models, vector databases, or Semgrep execution infrastructure.
- Extract functions and generate reusable representations once per project; reuse them across matching strategies.
- Keep model names, thresholds, batch sizes, and rule sources configurable through the existing configuration system.
- Preserve Java/Python-specific behavior, source locations, and the existing benchmark data formats.

**Fail-open behavior is required by default:** an infrastructure failure must never be interpreted as evidence that a project contains no vulnerable code.

1. If project or function extraction fails, or if part of the project cannot be processed, report the failure and bypass filtering for the affected project or unprocessed scope so the existing vulnerability detection agent can still inspect it.
2. If one matching strategy fails, record the error and continue with the remaining strategies.
3. If the small LLM stage fails, retain all candidates in the unified candidate pool and pass them to the large-model stage when possible.
4. If the large LLM stage fails, retain all candidates that reached that stage.
5. If the filter specification is missing, invalid, incompatible, or has no usable patterns, report that filtering was bypassed and allow the caller to pass the original project to the existing vulnerability detection agent.
6. Preserve Semgrep findings and relevant code regions that cannot be mapped to extracted functions as file-level candidates.

Return an explicit status distinguishing successful, partially successful, and bypassed filtering. Record errors and skipped stages; never silently convert a failure into an empty candidate list.

---

# 5. Testing requirements

Add tests using the existing test framework and fixtures from `vul-benchmark`. At minimum, cover:

- Java and Python donor projects and target projects.
- Extraction and before/after correspondence of modified functions.
- Classification of directly relevant, supporting, and unrelated functions.
- Generation and validation of source regexes, AST patterns, and semantic snippets.
- Validation with and without ground-truth labels, including vulnerable and fixed donor revisions.
- JSON serialization and deserialization of the filter specification.
- Each matching strategy independently, UNION and deduplication of candidates, and mapping of Semgrep findings (including file-level findings).
- Small- and large-model decisions for all three classifications, malformed responses, and model failures.
- Fail-open behavior and compatibility with the existing vulnerability detection agent.

Mock LLM and external service calls in unit tests. Run relevant existing tests as regression tests.

---

# 6. Implementation workflow and final report

1. Inspect the repository and identify reusable `vul-benchmark` components and their actual interfaces.
2. Implement the two functions using those components and the existing project conventions.
3. Add tests and run the relevant new and existing test suites.
4. Do not stop after producing an architectural proposal; implement the functionality in the existing repository. Avoid broad refactoring and new dependencies unless strictly necessary.

In the final report, describe the reused components, the implemented function signatures, the JSON filter structure, modified files, tests and results, and any remaining limitations or assumptions.
