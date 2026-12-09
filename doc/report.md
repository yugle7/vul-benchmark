# Отчёт о НИР_2026_Этап 2 (восстановленная версия)

## РЕФЕРАТ

**Ключевые слова:** ПОИСК УЯЗВИМОСТЕЙ, КОМПЬЮТЕРНАЯ БЕЗОПАСНОСТЬ, АНАЛИЗ ПРОГРАММНОГО КОДА, БОЛЬШИЕ ЯЗЫКОВЫЕ МОДЕЛИ, МАШИННОЕ ОБУЧЕНИЕ, АГЕНТНЫЕ И МУЛЬТИАГЕНТНЫЕ СИСТЕМЫ.

**Объект исследования НИР** – безопасность информационных систем.

**Цель промежуточного этапа НИР** – разработать первую версию экспериментального образца мультиагентной системы для автоматизированной классификации, объяснения и локализации уязвимостей в программном коде с использованием ограниченного набора примеров (далее – ЭО МАС АКОЛ), выполнить экспериментальную оценку качества первой версии ЭО МАС АКОЛ.

**Результаты промежуточного этапа работы:**

- Выполнен анализ существующих решений.
- Выполнена разработка методологии сбора бенчмарка для экспериментальной оценки качества ЭО МАС АКОЛ.
- Выполнен сбор первой версии бенчмарка для экспериментальной оценки качества ЭО МАС АКОЛ.
- Выполнена разработка первой версии ЭО МАС АКОЛ.
- Выполнена разработка методики экспериментальной оценки качества ЭО МАС АКОЛ. Выполнена разработка программного кода запуска экспериментов.
- Выполнена экспериментальная оценка качества ЭО МАС АКОЛ с использованием первой версии бенчмарка. Выполнено сравнение с существующими решениями.

---

## СОДЕРЖАНИЕ

- 1.1 Гибридные подходы: LLM + SAST.
- 1.2 Повышение информированности LLM-агентов с помощью SAST-контекста.
- 2 Разработка первой версии бенчмарка.
  - 2.1 Разработка методологии сбора бенчмарка для экспериментальной оценки качества.
  - 2.2 Сбор первой версии бенчмарка.
  - 2.3 Описание структуры первой версии бенчмарка.
- 3 Разработка первой версии экспериментального образца мультиагентной системы.
  - 3.1 Разработка модуля отбора кандидатов.
    - 3.1.1 Парсер функций по AST.
    - 3.1.2 Блок генерации регулярных выражений с помощью LLM.
    - 3.1.3 Блок поиска по эмбеддингам.
    - 3.1.4 Исследование методов генерации эмбеддингов кода и поиска по ним.
    - 3.1.5 Экспериментальная оценка качества модуля отбора кандидатов.
  - 3.2 Разработка модуля глубокого анализа кода.
    - 3.2.1 Анализ и сравнение существующих LLM и LLM-агентов.
    - 3.2.2 Экспериментальная оценка качества модуля глубокого анализа кода.
- 4 Экспериментальная оценка качества первой версии экспериментального образца мультиагентной системы.
  - 4.1 Подготовка данных.
  - 4.2 Методика экспериментов.
  - 4.3 Результаты экспериментов.
    - 4.3.1 Анализ уровня качества подходов классификации уязвимостей в зависимости от класса CWE.
    - 4.3.2 Анализ уровня качества первой версии ЭО МАС АКОЛ. Сравнение с существующими решениями.
  - 4.3.3 ЗАКЛЮЧЕНИЕ.
  - 4.4 СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ.
  - 4.5 ПРИЛОЖЕНИЕ А.
  - 4.6 ПРИЛОЖЕНИЕ Б.
  - 4.7 ПРИЛОЖЕНИЕ В.
  - 4.8 ПРИЛОЖЕНИЕ Г.

---

## ВВЕДЕНИЕ

В современных условиях угрозы компьютерной безопасности становятся одним из важнейших факторов риска для экономической деятельности предприятий. Степень успешности обеспечения качественной и эффективной информационной безопасности значительно влияет на репутацию, капитализацию и прибыль компаний, а также на сохранность личных данных и безопасность клиентов [1–5]. Одним из основных источников таких угроз являются уязвимости в программном коде.

Существующие решения для поиска уязвимостей в программном коде применяют подходы статического анализа функций, которые «основаны на правилах» и не учитывают контекст кода. В различных исследованиях было продемонстрировано, что подавляющее большинство уязвимостей невозможно корректно классифицировать без учёта контекста вызова изолированной функции, где эта уязвимость находится. При этом современные процессы непрерывной интеграции и непрерывного развертывания (CI/CD) программного обеспечения подразумевают не только своевременную классификацию уязвимостей в программном коде, но и их своевременное исправление. Поэтому также важно обеспечить объяснение и локализацию уязвимостей, что будет способствовать снижению трудоёмкости и повышению качества их последующего исправления.

Одним из возможных решений вышеуказанных задач представляется применение мультиагентных систем. В отличие от статичных моделей, мультиагентные системы могут выполнять весьма широкий перечень задач, таких как анализ программного кода на наличие уязвимостей, проверка кода на соответствие пользовательской и внутренней документации, проверка качества кода и соответствия его архитектуры заданным требованиям, и многие другие. Однако, несмотря на активное развитие данного направления, предложенные на сегодня решения, представленные в открытых источниках, всё ещё имеют значительный потенциал для улучшения и развития, в том числе в направлении обеспечения достаточного качества анализа уязвимостей в случаях, когда уязвимость была обнаружена относительно недавно и ещё не было собрано достаточно примеров для полноценного дообучения соответствующих моделей. Это открывает возможность для разработки новых агентов и мультиагентных систем, превосходящих существующие решения.

Таким образом, является актуальной разработка экспериментального образца мультиагентной системы для автоматизированной классификации, объяснения и локализации уязвимостей в программном коде с использованием ограниченного набора примеров на основе технологий искусственного интеллекта, мультиагентных систем и смежных технологий.

В рамках промежуточного этапа были поставлены следующие задачи:

- Анализ существующих решений.
- Разработка методологии сбора бенчмарка для экспериментальной оценки качества ЭО МАС АКОЛ.
- Сбор первой версии бенчмарка для экспериментальной оценки качества ЭО МАС АКОЛ.
- Разработка первой версии ЭО МАС АКОЛ.
- Разработка методики экспериментальной оценки качества ЭО МАС АКОЛ. Разработка программного кода запуска экспериментов.
- Экспериментальная оценка качества ЭО МАС АКОЛ с использованием первой версии бенчмарка. Сравнение с существующими решениями.

---

## 1 Разработка второй версии бенчмарка

### 1.1 Разработка методологии сбора второй версии бенчмарка

Современные научные…

### 1.2 Сбор второй версии бенчмарка для экспериментальной оценки качества

Гипотеза «скармливать правила Semgrep/CodeQL…

### 1.3 Параметры второй версии бенчмарка

Гипотеза «скармливать правила Semgrep/CodeQL…

---

## 2 Доработка ЭО МАС АКОЛ по результатам экспериментов

### 2.1 Доработка модуля отбора кандидатов

#### 2.1.1 Блоки Глеба

Сбор первой версии бенчмарка включает в…

#### 2.1.2 Блок Дмитрия (Детектор)

Сбор первой версии бенчмарка включает в…

### 2.2 Доработка модуля глубокого анализа кода

Сбор первой версии бенчмарка включает в…

### 2.3 Архитектура второй версии ЭО МАС АКОЛ

Полученная первая версия бенчмарка состоит из…

---

## 3 Экспериментальная оценка качества ЭО МАС АКОЛ с использованием второй версии бенчмарка

### 3.1 Экспериментальная оценка качества ЭО МАС АКОЛ

Модуль предназначен для…

#### 3.1.1 Экспериментальная оценка качества модуля отбора кандидатов

Методика экспериментов. Парсинг функций по AST…

Результаты. Парсинг функций по AST…

#### 3.1.2 Экспериментальная оценка качества модуля глубокого анализа кода

Методика экспериментов. Парсинг функций по AST…

Результаты. Парсинг функций по AST…

#### 3.1.3 Экспериментальная оценка качества ЭО МАС АКОЛ

Методика экспериментов. Парсинг функций по AST…

Результаты. Парсинг функций по AST…

#### 3.1.4 Сравнение с существующими решениями

Для задачи формирования… (IRIS, VCKG, Semgrep, CodeQL, Qwen3.5).

---

## 4 Подготовка ЭО МАС АКОЛ к интеграции в корпоративную ИТ-инфраструктуру

### 4.1 Архитектура интеграции

Архитектура…

### 4.2 Потоки данных

Архитектура…

### 4.3 Инструкция по запуску

Архитектура…

---

## ЗАКЛЮЧЕНИЕ

В рамках данного промежуточного этапа НИР была разработана первая версия экспериментального образца мультиагентной системы для автоматизированной классификации, объяснения и локализации уязвимостей в программном коде с использованием ограниченного набора примеров (ЭО МАС АКОЛ). Также была выполнена экспериментальная оценка качества первой версии ЭО МАС АКОЛ.

Были разработаны следующие основные элементы архитектуры первой версии ЭО МАС АКОЛ:

- Модуль отбора кандидатов, включающий в себя: блок анализа целевого проекта, блок генерации регулярных выражений, блок генерации сниппетов, блок поиска по эмбеддингам, блок формирования результатов.
- Модуль глубокого анализа программного кода, основанный на агентных подходах и использующий пару решений Trae Agent + Qwen3-Coder-480B-Instruct.

В рамках следующих этапов НИР планируется провести дополнительные исследования на доработку решения с целью повышения уровня качества его работы.

Работы в рамках данного промежуточного этапа НИР выполнены в полном объёме, полученные результаты соответствуют требованиям технического задания на выполнение НИР «Разработка экспериментального образца мультиагентной системы для автоматизированной классификации, объяснения и локализации уязвимостей в программном коде с использованием ограниченного набора примеров».

---

## СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ

1. Makridis C. A. Do data breaches damage reputation? Evidence from 45 companies between 2002 and 2018 // Journal of Cybersecurity. — 2021. — Vol. 7, no. 1. — tyab021.
2. Florackis C. [et al.]. Cybersecurity risk // The Review of Financial Studies. — 2023. — Vol. 36, no. 1. — P. 351–407.
3. Sarker I. H. [et al.]. Cybersecurity data science: an overview from machine learning perspective // Journal of Big Data. — 2020. — Vol. 7. — P. 1–29.
4. Tang M., Alazab M., Luo Y. Big Data for Cybersecurity: Vulnerability Disclosure Trends and Dependencies // IEEE Transactions on Big Data. — 2019. — Vol. 5, no. 3. — P. 317–329. — DOI: 10.1109/TBDATA.2017.2723570.
5. Friha O., et al. LLM-Based Edge Intelligence: A Comprehensive Survey on Architectures, Applications, Security and Trustworthiness // IEEE Open Journal of the Communications Society. — 2024. — Vol. 5. — P. 5799–5856. — DOI: 10.1109/OJCOMS.2024.3456549.
6. Ziyang Li., et al. IRIS: LLM-ASSISTED STATIC ANALYSIS FOR DETECTING SECURITY VULNERABILITIES [Электронный ресурс] // arXiv. — 2025. — URL: https://arxiv.org/pdf/2405.17238 (дата обращения: 27.05.2026).
7. Vaibhav A., et al. LLM-Driven SAST-Genius: A Hybrid Static Analysis Framework for Comprehensive and Actionable Security [Электронный ресурс] // arXiv. — 2025. — URL: https://arxiv.org/pdf/2509.15433v3 (дата обращения: 27.05.2026).
8. Wachiraphan C., et al. AgenticSCR: An Autonomous Agentic Secure Code Review for Immature Vulnerabilities Detection // arXiv. — 2025. — URL: https://arxiv.org/abs/2601.19138 (дата обращения: 27.05.2026).
9. Xueying D., et al. Vul-RAG: Enhancing LLM-based Vulnerability Detection via Knowledge-level RAG // arXiv. — 2025. — URL: https://arxiv.org/pdf/2406.11147 (дата обращения: 27.05.2026).
10. Shreshth R. MultiVer: Zero-Shot Multi-Agent Vulnerability Detection // arXiv. — 2025. — URL: https://arxiv.org/abs/2602.17875 (дата обращения: 27.05.2026).
11. Nancy L., et al. ZeroDayBench: Evaluating LLM Agents on Unseen Zero-Day Vulnerabilities for Cyberdefense // arXiv. — 2025. — URL: https://arxiv.org/html/2603.02297v1 (дата обращения: 27.05.2026).
12. Kryvosheieva D. Efficient Code Embeddings from Code Generation Models [Электронный ресурс] / D. Kryvosheieva, S. Sturua, M. Günther [et al.] // arXiv. — 2025. — URL: https://arxiv.org/abs/2508.21290 (дата обращения: 27.05.2026).
13. Liu Y. CodeXEmbed: A Generalist Embedding Model Family for Multilingual and Multi-task Code Retrieval [Электронный ресурс] / Y. Liu, R. Meng, S. Joty [et al.] // arXiv. — 2025. — URL: https://arxiv.org/abs/2411.12644 (дата обращения: 27.05.2026).
14. Herlocker J. L. Evaluating collaborative filtering recommender systems / J. L. Herlocker, J. A. Konstan, L. G. Terveen, J. T. Riedl // ACM Transactions on Information Systems. — 2004. — Vol. 22, No. 1. — P. 5–53. — DOI: 10.1145/963770.963772.

---

## ПРИЛОЖЕНИЕ А

### Промпт извлечения уязвимых и безопасных функций

```text
Perform static analysis of the security patch below.
Identify precisely which functions contain the vulnerability and which functions
implement the fix, based on the patch diff and vulnerability metadata.
## Vulnerability Metadata
CVE ID      : {cve_id}
CWE         : {cwe_id}
Description : {description}
## Patch Diff
{diff}
## Instructions
Analyze the diff carefully and produce two lists:
### vuln — Vulnerable functions (code removed by the patch)
For each function that contained the security flaw:
- **name**: Fully-qualified function or method name, including the enclosing
 class if applicable. Examples: `UserController.create`, `parse_options_header`,
 `XMLParser.deserialize`
- **path**: Exact file path as shown in the diff header (e.g. `src/auth/utils.py`)
- **lines**: The specific lines from the removed ("-") section of the diff that
 represent the exploitable construct. Include the minimal set of lines that
 clearly show the vulnerability — focus on the insecure call, expression, or
 logic, not boilerplate or surrounding context. Include more lines only when
 the vulnerability spans multiple related statements that are necessary to
 understand the flaw.
 If the vulnerability is implicit (i.e. the flaw is the *absence* of a check
 rather than a dangerous call), include the lines where that check should have
 been — for example, the call that proceeds without validation, or the point
 in the control flow where the missing guard should appear. Never include
 function signatures, docstrings, or decorator lines as the sole content of lines.
- **description**: One precise sentence describing the security flaw in this
 function, referencing the specific construct (e.g. "Calls exec() on unsanitized
 user input, enabling arbitrary code execution").
### safe — Fixed functions (code added by the patch)
For each function that implements the fix:
- **name**: Fully-qualified function or method name (same format as above)
- **path**: Exact file path as shown in the diff
- **lines**: The specific lines from the added ("+") section that implement the
 secure fix. Same rules as vuln lines: minimal set showing the secure construct,
 no signatures or docstrings.
### Exclusion criteria — do NOT include:
- Test files, test methods, or test fixtures
- Import statements, configuration constants, or version bumps
- Functions where only comments, whitespace, or formatting changed
- Helper functions whose changes are not directly security-relevant
If the patch touches multiple functions across multiple files, list all that are
directly relevant to the vulnerability.
Respond strictly in the required JSON format with no additional commentary.
```

### Промпт генерации обобщённых паттернов

```text
Analyze the security vulnerability described below and generate general-purpose guidance.
## Vulnerability Metadata
CVE ID      : {cve_id}
CWE         : {cwe_context}
Description : {description}
## Identified Vulnerable Functions
{vuln_context}
## Patch Diffs (for analysis only)
{diff}
## Task
Based on the vulnerability class, identified functions, and patches, generate:
1. **name** — Concise vulnerability name (under 10 words) capturing the root cause.
  Examples: "SQL Injection via Unsanitized Query Parameter", "Path Traversal in File Upload"
2. **remediation** — General remediation guidance applicable to this class of
  vulnerability, not specific to the project above. Explain the root cause
  and the correct fix approach.
3. **vuln.patterns** — General regex patterns that identify this class of
  vulnerability in {language} code. Patterns must be applicable across
  different codebases, not tied to specific function names or variable names
  from the patch above.
4. **vuln.examples** — 2–4 generic code snippets illustrating the vulnerable
  construct, with a brief explanation. Based on the patch but written as
  general examples.
5. **safe.patterns** — General regex patterns identifying the secure alternative
  for this vulnerability class.
6. **safe.examples** — 2–4 generic code snippets illustrating the secure construct.
Requirements:
- Patterns and examples must be GENERAL — applicable to any codebase, not just this project
- Do not use specific variable/function names from the patch in patterns
- Respond strictly in the required JSON format
```

---

## ПРИЛОЖЕНИЕ Б

### Пример записи `vuln_patches.jsonl`

```json
{
  "id": 1247,
  "project": "tensorflow/tensorflow",
  "language": "python",
  "cve_ids": ["CVE-2021-29545"],
  "cwe_ids": ["CWE-125"],
  "description_cve": {
    "CVE-2021-29545": "TensorFlow allows out-of-bounds read due to missing validation of tensor dimensions"
  },
  "description_cwe": {
    "CWE-125": {
      "name": "Out-of-bounds Read",
      "description": "Read past buffer boundaries",
      "extended_description": "Can lead to information disclosure or crash"
    }
  },
  "states": [
    {
      "commit": "a74768f8198b8",
      "message": "Fix OOB read",
      "diff": {
        "files": [
          {
            "filename": "quantized_conv_ops.cc",
            "patch": "@@ -189,6 +189,10 @@\n const Tensor& filter = context->input(1);\n const Tensor& bias = context->input(5);\n"
          }
        ]
      }
    }
  ],
  "vuln": [
    {
      "name": "QuantizedConv2DOp.Compute",
      "path": "quantized_conv_ops.cc",
      "lines": [
        "const Tensor& filter = context->input(1);",
        "const Tensor& bias = context->input(5);"
      ],
      "description": "Missing validation of tensor dimensions before use"
    }
  ],
  "safe": [
    {
      "name": "QuantizedConv2DOp.Compute",
      "path": "quantized_conv_ops.cc",
      "lines": [
        "OP_REQUIRES(context, filter.dims() == 4, ...)",
        "OP_REQUIRES(context, bias.dims() == 1, ...)"
      ]
    }
  ],
  "published": "2021-05-14T20:15:00"
}
```

### Пример записи `cve_dictionary.jsonl`

```json
{
 "cve_id": "CVE-2021-29545",
 "cwe_ids": ["CWE-125"],
 "name": "Out-of-bounds Read via Missing Validation",
 "description_cve": "TensorFlow allows out-of-bounds read due to missing checks",
 "description_cwe": {
   "CWE-125": {
     "name": "Out-of-bounds Read",
     "description": "Read outside valid memory bounds",
     "extended_description": "Leads to memory disclosure or crash"
   }
 },
 "remediation": "Validate tensor dimensions before access",
 "vuln": {
   "patterns": [
     "input\\([^)]*\\)(?!.*check)",
     "context->input\\(.*\\)"
   ],
   "examples": [
     "const Tensor& t = context->input(1); process(t);"
   ]
 },
 "safe": {
   "patterns": [
     "OP_REQUIRES\\(.*dims\\(\\)",
     "CHECK.*dims"
   ],
   "examples": [
     "OP_REQUIRES(context, t.dims() == 4, ...);"
   ]
 },
 "published": "2021-05-14T20:15:00"
}
```

### Пример записи `cwe_dictionary.jsonl`

```json
{
 "id": "CWE-125",
 "name": "Out-of-bounds Read",
 "description": "Reading data outside buffer boundaries",
 "extended_description": "Can expose sensitive memory or cause crashes",
 "consequences": [
   {
     "scope": ["Confidentiality"],
     "impact": ["Information Disclosure"],
     "likelihood": "High"
   }
 ],
 "detection_methods": [
   {
     "method": "Static Analysis",
     "description": "Detects unsafe memory access patterns",
     "effectiveness": "Moderate"
   }
 ],
 "mitigations": [
   {
     "phase": "Implementation",
     "description": "Use bounds checking for all memory access"
   }
 ],
 "phases": ["Implementation"],
 "taxonomy": {
   "cert_c": ["ARR30-C"]
 }
}
```

---

## ПРИЛОЖЕНИЕ В

### Промпт для генерации регулярных выражений

````text
You are an expert in software security and static analysis.
You know that this vulnerability belongs to **{cwes}**.
### Your goal: generalise beyond this one example
The code below is a single instance of a broader class of {cwes} vulnerabilities.
Your patterns must catch **other {cwes} instances in different projects** — not just this exact code.
### Step 0 — Anonymize the code (do this mentally before writing patterns)
Rewrite both snippets in your head, replacing every project-specific identifier
with a generic placeholder:
  - Custom class names       → Class0, Class1, ...
  - Custom method names      → method0, method1, ...
  - Custom variable names    → var0, var1, ...
  - String/numeric literals  → "..." / 0
  - Keep: Java keywords, primitive types, standard library names (String, List,
    Map, InputStream, ObjectInputStream, Runtime, etc.), and well-known framework
    names (freemarker, velocity, ognl, ...) ONLY if they are the root cause.
Use ONLY the anonymized version when constructing patterns. This ensures your
regex fires on structurally equivalent code in any project, not just this one.
### Step 1 — Recall the CWE class
Based on your knowledge of {cwes}, list mentally:
  - The canonical dangerous construct this CWE describes (e.g., "missing depth limit", "incomplete denylist", "unsafe deserialisation entry point").
  - 2-3 typical syntactic manifestations of this construct in {language} code (not from the example — from your general knowledge of the CWE).
### Step 2 — Calibrate against the example
Use the BEFORE/AFTER pair below to confirm or refine your mental model:
  - Does the example match the canonical construct?
  - What syntactic detail in BEFORE is the clearest marker of this CWE?
  - Does AFTER add something that is *always* present in fixed code for this CWE?
### Step 3 — Write cross-project patterns
Write 2-4 regex patterns that:
  - Capture the **CWE-level structural construct**, not project-specific details.
  - Would fire on code from an unrelated project that has the same CWE weakness.
  - Use `\w+`, `\s*`, `.*?` instead of concrete identifiers.
### Vulnerability context
{description}
**Vulnerable method code:**
```{language}
{before["snippet"]}
```
**Fixed method code:**
```{language}
{after["snippet"]}
```
### Cross-project generalization requirement (mandatory)
The code example is ONE instance of the vulnerability. Your patterns will be
run against code from DIFFERENT projects that have the same weakness.
Before finalizing each pattern, apply this mental test:
  "If a different team wrote functionally equivalent but syntactically different
   code — different class names, method names, variable names, package names —
   would my pattern still fire on the vulnerable version and stay silent on the
   fixed version?"
Concrete rules:
- **FORBIDDEN in patterns**: project-specific class names (e.g. `JinjavaInterpreter`,
  `MyCustomResolver`), project method names (e.g. `isRestrictedClass`), project-specific
  constant strings or package names that are NOT part of the Java standard library or a
  widely-used framework (e.g. `com.example.` prefixes).
- **ALLOWED**: Java standard library APIs that ARE the root cause (e.g. `ObjectInputStream`,
  `Runtime\.exec`, `Class\.forName`), well-known framework APIs (e.g. `freemarker`,
  `velocity`, `ognl`), and structural/syntactic constructs (e.g. `instanceof\s+\w+`,
  `startsWith\s*\(`, a sequence of type-check conditions).
- Replace any project-specific identifier with `\w+` or `[A-Za-z_]\w*`.
- If the only distinguishing feature is a project-specific name, widen the pattern
  to capture the structural construct and lower the confidence score accordingly.
Output ONLY a JSON object, no prose, no markdown fences:
{
  "regexes": [
    {
      "pattern": "python-compatible regex",
      "flags": ["DOTALL", "MULTILINE"],
      "description": "what this targets and why it finds similar vulnerable code",
      "confidence": 0.0
    }
  ]
}
confidence: 0.8-1.0 = very confident, 0.5-0.79 = moderate, <0.5 = low.
````

---

## ПРИЛОЖЕНИЕ Г

### Промпт для генерации сниппетов уязвимого кода

````text
You are an expert in software security and static analysis. Your task is to generate **realistic vulnerable and fixed code examples** for a given security weakness. These examples will be used for **semantic code search** – the embedding of a vulnerable snippet must be close to embeddings of real-world vulnerable code. Therefore, each example must be a typical, non-trivial instance of the weakness.
### Input
- **Vulnerability description** (CVE/CWE/summary):
{description}
- **Target programming language**: {q['language']}
### Style reference (only for format, do NOT copy content)
Below is one example of a vulnerable snippet and its fix. It shows the **expected style, level of detail, and realism**. Generate **new, different** examples that illustrate other variants of the same weakness.
**Vulnerable snippet:**
```{q['language']}
{before['snippet']}
```
**Fixed snippet:**
```{q['language']}
{after['snippet']}
```
### Task
Generate **multiple** (typically 3 to 5) *new* pairs of vulnerable and fixed code snippets. Each pair is a short (5–20 lines per snippet), **self-contained** function/method that clearly shows the weakness and its fix. The examples must cover **different realistic contexts** of the same weakness. For example, vary:
- The source of untrusted data (request parameter, file, env var, database record, etc.).
- The sink (dangerous API, SQL query, system call, etc.).
- The placement of the missing validation (input vs. after decoding).
- Control flow (if-guard, loop, exception handling).
### Critical requirements for embedding quality
- **Semantic closeness**: All vulnerable snippets must share the same **core data-flow pattern** (source → no sanitization → sink). Different patterns (e.g., command injection via `os.system` vs `subprocess.call`) are allowed if they are both common for the same CWE.
- **Minimal fixes**: The fixed version must change **only the necessary lines** to eliminate the vulnerability (add validation, switch to safe API, encode output, etc.). Do not rewrite the entire function.
- **No noise**: Avoid comments like `// FIXME`, `// vulnerable`, `// unsafe`. Do not include `TODO`, `# nosec`, or any marker that would not appear in real code. Keep comments only for non-obvious logic.
- **Realistic naming**: Use plausible function/variable names (`authenticateUser`, `buildQuery`, `loadConfig`). Avoid `foo`, `bar`, `test`.
- **Syntactic correctness**: The code must compile/parse in {q['language']} (assuming necessary imports are present). Use common standard library functions.
- **Length**: 5–20 lines per snippet. Prefer **short but complete** methods (parameters, return, a few lines of logic). Do not truncate in the middle of a statement.
### Examples of what to AVOID
- Trivial `eval(user_input)` or `os.system("echo " + name)` – these are too obvious and rarely appear in real codebases.
- Overly complex examples (>30 lines) or toy code (`x = input(); exec(x)`).
- Fixes that change the program logic (e.g., adding error handling that aborts early when the original did not).
- Invalid JSON escaping (double quotes inside code strings must be escaped as `\"`).
### Output format
Return **only** a valid JSON object. Do not wrap it in markdown ```json ... ```. Use this exact structure:
{
    "examples": [
        {
            "vulnerable_snippet": "code line 1\ncode line 2",
            "fixed_snippet": "code line 1\ncode line 2",
            "description": "Short (one sentence) explanation of the vulnerability pattern in this example and how the fix mitigates it.",
            "confidence": "high"
        }
    ]
}
**Escaping rules**: For each snippet, replace every backslash `\` with `\\` and every double quote `"` with `\"`. Use `\n` for newlines. You can generate the JSON using `json.dumps` in your mind.
**Description field** – keep it concise but informative for a human reviewer. It is optional but strongly recommended.
### Important reminder
Do not output any text before or after the JSON. The first character must be `{` and the last character `}`.
````

---

## ПРИЛОЖЕНИЕ Д

### Промпт для группировки уязвимостей на подклассы в одном классе CWE

````text
You are an expert in software security and code vulnerability analysis.
Your task: compare **two vulnerabilities of the same CWE class** using **only** their provided descriptions and vulnerable code snippets.  
You will receive two entries (Vulnerability A and B). Each may contain: summary, description, code snippet.
Based **strictly** on the given information, assess similarity using the weighted criteria below.
---
## Weighted similarity criteria (total 100%)
| Criterion                           | Weight | What to look for              |
|-------------------------------------|--------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **1. Root cause**                   | 40%    | Same underlying flaw? (e.g., missing input sanitization, unsafe deserialization, lack of output encoding, broken access control)                                                         |
| **2. Attack vector & exploitation** | 25%    | How an attacker triggers it: (e.g., which parameter/header/field? GET/POST? blind vs error-based? local vs remote?)                                                                       |
| **3. Code pattern**                 | 25%    | Similar vulnerable code constructs: (e.g., string concatenation into SQL/query, unsafe eval, usage of `sprintf` without length check, missing `escape` call) – compare both syntax and logic |
| **4. Context / environment**        | 10%    | Where it runs: (e.g., web (frontend/backend), API, mobile app, CLI tool, database stored procedure)      |
---
## Handling missing or partial data
- If one entry lacks a code snippet → compare only descriptions, reduce `confidence` proportionally (e.g., from 1.0 to 0.6–0.7).
- If both lack code snippets → rely on root cause + attack vector only; `confidence` ≤ 0.6.
- If both have full information → `confidence` can be high (0.9–1.0).
---
## Step-by-step reasoning before output (do it silently, then output JSON)
1. **Root cause** – identical, similar, or different? (one sentence)
2. **Attack vector** – exact same method? different but same family?
3. **Code pattern** – compare unsafe function calls, concatenation style, missing checks. Note if both use same programming language or same dangerous API.
4. **Context** – web/database/CLI, etc.
Then compute weighted similarity score.
---
## Score interpretation (similarity)
- **0.0** – completely unrelated (should not happen for same CWE, but possible if no overlap at all)
- **0.1–0.3** – very little similarity (same CWE but different mechanisms, e.g., SQL injection via `ORDER BY` vs via `UNION`)
- **0.4–0.6** – moderate (same root cause, but different attack vectors or code patterns significantly differ)
- **0.7–0.8** – high (same root cause + similar vector + similar code pattern, only minor differences like parameter name or DB type)
- **0.9–1.0** – almost identical (only trivial differences: different variable names, same logic and context)
---
## Output format (raw JSON only, no backticks, no extra text)
```json
{
    "similarity": <0.0–1.0>,
    "confidence": <0.0–1.0>,
    "reasoning": "<max 60 words, explaining key similarities/differences per criteria>"
}
```
---
## Example 1: High similarity (both SQL injection via concatenation)
**Vulnerability A:**
### Vulnerability context
- CVE: CVE-2023-1234
- CWE: CWE-89
- Summary: SQL injection in login parameter
- Details:
User input from 'username' POST parameter is concatenated directly into an SQL query.
### Vulnerable code snippet:
```java
String username = request.getParameter("username");
Statement stmt = conn.createStatement();
ResultSet rs = stmt.executeQuery("SELECT * FROM users WHERE name = '" + username + "'");
```
**Vulnerability B:**
### Vulnerability context
- CVE: CVE-2023-5678
- CWE: CWE-89
- Summary: SQL injection in product search
- Details:
  User input from 'productId' GET parameter is concatenated into an SQL DELETE query.
### Vulnerable code snippet:
```java
String pid = request.getParameter("productId");
Statement stmt = conn.createStatement();
stmt.executeUpdate("DELETE FROM products WHERE id = " + pid);
```
**Output:**
```json
{
    "similarity": 0.93, 
    "confidence": 0.99, 
    "reasoning": "Both concatenate user input into SQL query (root cause identical). Different parameters and SQL operations but same code pattern and web context. High similarity."
}
```
---
## Example 2: Moderate similarity (same root cause, different attack vectors)
**Vulnerability A:**
### Vulnerability context
- CVE: CVE-2024-2001
- CWE: CWE-22
- Summary: Path traversal in file download
- Details:
User-controlled 'filename' parameter concatenated into file path without sanitization, allowing '../' sequences.
### Vulnerable code snippet: 
```java
String filename = request.getParameter("filename");
File file = new File("/var/www/uploads/" + filename);
FileInputStream fis = new FileInputStream(file);
```
**Vulnerability B**
### Vulnerability context
- CVE: CVE-2024-2002
- CWE: CWE-22
- Summary: Path traversal during ZIP extraction
- Details:
Application extracts uploaded ZIP entries using entry names directly. Malicious ZIP can contain '../' sequences to write outside target directory.
### Vulnerable code snippet: 
```java
ZipInputStream zis = new ZipInputStream(uploadedFile.getInputStream());
ZipEntry entry;
while ((entry = zis.getNextEntry()) != null) {
    File outFile = new File("/opt/app/extract/" + entry.getName());
    FileOutputStream fos = new FileOutputStream(outFile);
}
```
**Output:**
```json
{
    "similarity": 0.52,
    "confidence": 0.91,
    "reasoning": "Same root cause (missing path validation) and CWE-22. Different attack vectors: direct parameter vs ZIP entry injection. Code patterns differ: simple concatenation vs ZIP iteration. Moderate similarity."
}
```
---
Now compare the following two vulnerabilities (same CWE class):
**Vulnerability A:**  
{get_description(src)}
{get_vulnerable_snippets(src)}
**Vulnerability B:**  
{get_description(dst)}
{get_vulnerable_snippets(dst)}
Produce your output **as a raw JSON object only**.
````

---

## ПРИЛОЖЕНИЕ Е

### Промпт для отбора уязвимых функций и релевантных fix-коммитов

```text
Role  : security researcher. Approach: maps known CVE/CWE description explicitly to the function. Key difference from D1: asks "Would an attacker exploiting THIS CVE pass through this function?". More precise on cases where the CVE description clearly identifies the vulnerable component.
"""
SYSTEM = "You are an experienced security researcher."
INSTRUCTIONS = """\
## Role: security researcher verifying a patch
You know the vulnerability (CVE/CWE/summary above).
Your job: find whether THIS function pair is where the vulnerability was fixed.
### Step 1 — Identity
Same function check (rename allowed, different logic → false).
### Step 2 — Map vulnerability to BEFORE
Given the CVE/CWE/summary above:
  - Does BEFORE contain the pattern described by the vulnerability?
  - Is the weakness reachable in BEFORE?
  - Would an attacker exploiting this CVE pass through this function?
If yes → has_vulnerability=true.
If BEFORE is a test, stub, or unrelated helper → has_vulnerability=false.
### Step 3 — Verify fix in AFTER
Does AFTER introduce the mitigation described or implied by the CVE fix?
  - Adds validation / sanitization / filter / check → is_fixed=true
  - Cosmetic change → is_fixed=false
### Step 4 — Relevance
10 = this is THE function where the CVE vulnerability lived
7-9 = direct participant in the fix chain
4-6 = peripheral — related but not central
1-3 = collateral change
0 = same_function=false
"""
TEMPLATE = """\
You are an experienced security researcher.
Project: {project}  Language: {language}
## Vulnerability context
- CVE: {cve}
- CWE: {cwe}
- Summary: {summary}
- Details:
{details}
## Role: security researcher verifying a patch
You know the vulnerability (CVE/CWE/summary above).
Your job: find whether THIS function pair is where the vulnerability was fixed.
### Step 1 — Identity
Same function check (rename allowed, different logic → false).
### Step 2 — Map vulnerability to BEFORE
Given the CVE/CWE/summary above:
  - Does BEFORE contain the pattern described by the vulnerability?
  - Is the weakness reachable in BEFORE?
  - Would an attacker exploiting this CVE pass through this function?
If yes → has_vulnerability=true.
If BEFORE is a test, stub, or unrelated helper → has_vulnerability=false.
### Step 3 — Verify fix in AFTER
Does AFTER introduce the mitigation described or implied by the CVE fix?
  - Adds validation / sanitization / filter / check → is_fixed=true
  - Cosmetic change → is_fixed=false
### Step 4 — Relevance
10 = this is THE function where the CVE vulnerability lived
7-9 = direct participant in the fix chain
4-6 = peripheral — related but not central
1-3 = collateral change
0 = same_function=false
## BEFORE
- Package  : {before_package}
- Function : {before_name}
- Inputs   : {before_inputs}
- Output   : {before_output}
```{language}
{before_snippet}
```
Callers/callees:
```{language}
{before_context}
```
## AFTER
- Package  : {after_package}
- Function : {after_name}
- Inputs   : {after_inputs}
- Output   : {after_output}
```{language}
{after_snippet}
```
Callers/callees:
```{language}
{after_context}
```
Output ONLY this JSON, no prose, no fences:
{
  "fixed": true or false,
  "relevance": integer 0-10,
  "confidence": "high", "medium", or "low",
  "reasoning": "1-3 sentences"
}
fixed=true only if: same function AND before has vulnerability AND after fixes it.
relevance: 0=different functions or no vuln, 1-3=minor, 4-6=unclear, 7-9=strong fix, 10=unambiguous.
```
