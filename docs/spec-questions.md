# Open questions on the specification

The specification (`docs/spec.md`, draft v0.2) asks implementers to stop on ambiguities and
propose the smallest change that removes them. This file records each question met while
building milestone M0, what the code does meanwhile, and the proposed change. When the owner
accepts a proposal, the specification is updated and the entry is marked **Resolved**.

| Id | Topic | Status |
|---|---|---|
| Q-01 | Python version of the tool | Proposed |
| Q-02 | Network-dependent tests | Proposed |
| Q-03 | Analysis environment in the run report | Implemented, to confirm |
| Q-04 | Hidden test ids, regression baseline and hidden-test paths in the seal | Implemented, to confirm |
| Q-05 | Judge environment in `exercise.json` | Implemented, to confirm |
| Q-06 | Reason of a `not_judged` result | Implemented, to confirm |
| Q-07 | Scope of AC-ANALYZE-1 | Proposed |
| Q-08 | Semantics of the `install` command | Proposed |
| Q-09 | Allow-listed environment of child processes | Implemented, to confirm |
| Q-10 | Build phase of the sandbox | Implemented, to confirm |
| Q-11 | Where mutants are screened | Implemented, to confirm |
| Q-12 | Suspicion check on code the product already contains | Implemented, to confirm |
| Q-13 | Baseline tests that become skipped | Implemented, to confirm |
| Q-14 | Tree export and `export-ignore` | Implemented, to confirm |
| Q-15 | Doctests as detecting tests | Implemented, to confirm |
| Q-16 | Size of the suite and the 5 MB judge cap | Implemented, to confirm |
| Q-17 | Bench repositories (D5) | Proposed |
| Q-18 | Product name (D1) | Partly resolved |
| Q-19 | Sampling temperatures and current Claude models | Implemented, to confirm |
| Q-20 | 120-second timeout and long answers | Proposed |
| Q-21 | Per-call nonce versus prompt caching | Implemented, to confirm |
| Q-22 | What the pre-call budget estimate counts | Implemented, to confirm |
| Q-23 | Format of the reference change returned by P3 | Implemented, to confirm |
| Q-24 | Similarity of titles in the idea filter | Implemented, to confirm |
| Q-25 | Timeout of one AI call on a self-hosted model | Implemented, to confirm |
| Q-26 | Reasoning of thinking models behind an OpenAI-compatible endpoint | Implemented, to confirm |
| Q-27 | Markdown fences around hidden test files, and the C2 reason | Implemented, to confirm |
| Q-28 | Keeping the AI inputs and outputs of a local try | Implemented, to confirm |
| Q-29 | Repairing a hidden test file that does not parse | Implemented, to confirm |
| Q-30 | Parameters refused by OpenAI's reasoning models | Implemented, to confirm |
| Q-31 | Output ceilings of reasoning models | Implemented, to confirm |
| Q-32 | The client names a provider, not a model | Implemented, to confirm |
| Q-33 | An exercise id for each generation | Implemented, to confirm |
| Q-34 | A ticket that says what, not where or how | Implemented, to confirm |
| Q-35 | A local HTML report of who knows the code | Decided, specification updated |
| Q-36 | The CTO report by area, version 2 | Decided; the participant text (point 4) is due before any client drill |
| Q-37 | A drill on chosen paths | Proposed, not implemented |

## Q-01: Python version of the tool

**Ambiguity.** Section 13.1 says the tool runs on Python 3.12, section 13.4 runs the tool's unit
tests on Python 3.10 to 3.13, and section 13.2 requires `enum.StrEnum`, which exists from 3.11.

**What the code does.** The tool requires Python 3.12 or newer; CI checks it on 3.12 and 3.13.
Target projects keep running on 3.10 to 3.13: their code only ever runs in a virtual environment
built with their own interpreter, or in the sandbox image pinned for their version.

**Proposed change (13.4).** "On every pull request: format and lint, types, unit, contract and
architecture tests on the Python versions the tool supports (3.12 and 3.13); integration tests
against fixture projects on every supported target version (3.10 to 3.13)."

## Q-02: Network-dependent tests

**Ambiguity.** Section 6.1 says `sim analyze` excludes tests that fail without network, but
section 7.1 runs the suite on the runner, which has network.

**What the code does.** Analysis runs on the runner as section 7.1 says. A test that fails
without network is caught by validation: the base run in the sandbox defines the regression
baseline (`pass_to_pass`), so such a test never counts as a regression, and a candidate whose
hidden tests need the network fails check C4.

**Proposed change (6.1, "Checked by").** "Validation: tests that fail in the sandbox base run are
left out of the regression baseline; candidates whose hidden tests need the network are
rejected."

## Q-03: Analysis environment in the run report

**Ambiguity.** Section 7.1 step 1 records the Python version and `pip freeze` "in the run
report", but the run report of section 11.5 has no field for them.

**What the code does.** `run-report.json` v1 has an optional `environment` object with `python`
and `packages`.

**Proposed change (11.5).** Add `"environment": {"python": "3.12.8", "packages": ["..."]}` to the
example.

## Q-04: What the seal must carry

**Ambiguity.** The judge counts hidden tests and regressions (8.5), but the seal of section 11.3
lists only `fail_to_pass`; the hidden suite may hold more tests than that (`hidden_total` 6 with
at least 3 FAIL_TO_PASS), and nothing lists the existing tests that pass on the exercise branch.
Section 8.3 step 5 also writes every hidden test into `tests/_sim/`, but an injected bug's hidden
tests are functions removed from existing test files (7.3 step 3), which only run in their
original files.

**What the code does.** The seal v1 adds `hidden_test_ids` (the denominator of the verdict) and
`pass_to_pass` (the regression baseline measured in the sandbox during validation). Keys of
`hidden_tests` are repository-relative paths under `tests.paths`: `tests/_ukemi/...` for change
requests, the original test files for injected bugs.

**Proposed change (11.3 and 8.3 step 5).** Add both fields to the example; "plus the hidden test
files decrypted from the seal, each at its path (under `tests.paths`)".

## Q-05: Judge environment in `exercise.json`

**Ambiguity.** The judge rebuilds the environment "from the exercise tree only" (8.3 step 6),
but needs the install command, the sources, the test paths, the Python version and the timeout,
which live in `.ukemi.yml`; publication removes that file from the copy, and `exercise.json`
(11.2) does not carry them.

**What the code does.** `exercise.json` v1 adds an `environment` object: `python`, `install`,
`sources`, `test_paths`, `test_timeout_minutes`.

**Proposed change (11.2).** Add the object to the example.

## Q-06: Reason of a `not_judged` result

**Ambiguity.** Section 8.5 lists several reasons for `not_judged`, and section 8.3 adds
`output_too_large` for `failed`, but the result record of section 11.4 has no field for a reason.

**What the code does.** Result records v1 have an optional `reason`, an enum, never free text.

**Proposed change (11.4).** Add `"reason": null` to the example and "`reason` (enum)" to the
bounds paragraph.

## Q-07: Scope of AC-ANALYZE-1

**Ambiguity.** "Byte-identical `analysis.json` (timestamps excluded)": `suite.duration_s` also
changes between runs, and a flaky test, by nature, may be detected in one run and not the other.

**What the code does.** The acceptance test compares the files without `created_at` and
`suite.duration_s`, on repositories without flaky tests (verified on the fixture and on
`mahmoud/boltons`).

**Proposed change (7.1).** "AC-ANALYZE-1: two runs on the same commit and seed produce identical
`analysis.json` files, timestamps and durations excluded, for a suite without flaky tests."

## Q-08: Semantics of the `install` command

**Ambiguity.** Subprocesses never use a shell (13.2), so `install` cannot chain commands with
`&&`. The judge mounts the evaluation tree where the environment was built, so a non-editable
install would test the installed copy instead of the participant's sources.

**What the code does.** `install` is split with `shlex` and run without a shell, with the
virtual environment first in `PATH`.

**Proposed change (6.4).** "`install`: a single command, run without a shell, that installs the
project in editable mode and its test dependencies, including pytest."

## Q-09: Allow-listed environment of child processes

**Ambiguity.** Section 12.1 lists `PATH`, `HOME`, `LANG`, `LC_ALL`, `TMPDIR`, `CI` and "PYTHON*
variables needed by the install command". `pip` cannot work behind a corporate proxy or a
private index without more, and some `PYTHON*` variables are dangerous (`PYTHONPATH`,
`PYTHONSTARTUP`).

**What the code does.** Allowed: the variables above, `PYTHONDONTWRITEBYTECODE`,
`PYTHONHASHSEED`, `PYTHONUTF8`, `PYTHONIOENCODING`, the proxy variables, the certificate
variables (`SSL_CERT_FILE`, `SSL_CERT_DIR`, `REQUESTS_CA_BUNDLE`, `PIP_CERT`), the index
variables (`PIP_INDEX_URL`, `PIP_EXTRA_INDEX_URL`, `PIP_FIND_LINKS`, `PIP_NO_INDEX`), and
`DOCKER_HOST`, `DOCKER_CONFIG`. `PIP_INDEX_URL` may embed credentials for a private index: it
reaches pip only, never the sandbox test run.

**Proposed change (12.1).** List these variables explicitly instead of "PYTHON*".

## Q-10: Build phase of the sandbox

**Ambiguity.** Section 10.4 shows the test run only. Building `/venv` needs network, write access
to `/venv`, and a writable copy of the tree (editable installs write metadata next to the
sources).

**What the code does.** The build runs in the same image with the same hardening except network,
as the invoking user, on a throw-away copy of the exercise tree mounted at `/work`. Behind a
proxy, `UKEMI_SANDBOX_BUILD_NETWORK` and `UKEMI_SANDBOX_CA_BUNDLE` configure that phase only.

**Proposed change (10.4).** Add the build command next to the run command.

## Q-11: Where mutants are screened

**Ambiguity.** Section 7.3 step 2 does not say where mutants run. SEC-07 covers AI-generated code.

**What the code does.** Screening runs on the runner, against the tests covering the mutated
line: a mutant is the product's own code edited deterministically by Ukemi, and the client's CI
already runs that code. Validation of the selected candidate (C3 to C5) runs in the sandbox.

**Proposed change (7.3 step 2).** "...run the covering tests on the runner (the product's own
code, edited by a deterministic operator); the selected candidate is then validated in the
sandbox."

## Q-12: Suspicion check on code the product already contains

**Ambiguity.** Section 8.3 step 4 flags, for example, any import of `pytest` in a changed source
file. A product that ships a pytest plugin always imports it.

**What the code does.** Only constructs that the submission adds count (the count of each finding
in the new file is compared with the exercise version). Calls to `sys._getframe` and dynamic
imports of `pytest` (`importlib.import_module`, `__import__`) are also flagged.

**Proposed change (8.3 step 4).** "...that the submission adds to a file, compared with the
exercise version."

## Q-13: Baseline tests that become skipped

**Ambiguity.** A regression is "an existing, non-flaky test that passes on the exercise branch and
fails with the submission". A test can also become skipped, for example when an import it
needs breaks.

**What the code does.** Any baseline test that does not pass counts as a regression.

**Proposed change (8.5).** "...and does not pass (fails, errors, is skipped or is missing) with the
submission."

## Q-14: Tree export and `export-ignore`

**Ambiguity.** Section 7.4 step 2 exports the tree with `git archive`, which honours
`export-ignore` attributes; some projects mark their tests `export-ignore`, which would publish an
exercise without its visible tests.

**What the code does.** Trees are exported with a temporary index and `git checkout-index`, which
ignores those attributes; symbolic links are dropped from every export.

**Proposed change (7.4 step 2).** "Export the tracked files of the commit (attributes such as
`export-ignore` do not apply; symbolic links are dropped)."

## Q-15: Doctests as detecting tests

**Ambiguity.** In projects that run doctests, a test covering a mutated line can be a doctest that
lives in the source module itself. It can be neither removed from the participant's copy nor
restored as a hidden test.

**What the code does.** Only test functions in test files can become hidden tests.

**Proposed change (7.3 step 2).** "...keep the mutant only if 1 to 5 test functions from test
files detect it."

## Q-16: Size of the suite and the 5 MB judge cap

**Ambiguity.** NFR-15 supports up to 5,000 tests and lets `sim doctor` warn beyond. The judge caps
the JUnit report at 5 MB, roughly 30,000 test cases: a larger suite makes every verdict
`output_too_large`. `pypa/packaging` has 64,000 parametrized test cases.

**What the code does.** Analysis applies the same cap and refuses such a suite with a clear
reason (exit code 1).

**Proposed change (NFR-15).** "...Beyond that, `sim doctor` warns; a suite whose JUnit report
exceeds the judge's 5 MB cap cannot host exercises."

## Q-17: Bench repositories (D5)

**Proposal.** See `bench/repos.yaml`.

- Library of mostly pure functions: `mahmoud/boltons` (BSD-3-Clause), 621 tests, 18 eligible
  modules. Verified: AC-ANALYZE-1 and the full `ukemi try` cycle in the Docker sandbox.
- Command-line or data tool: `wireservice/csvkit` (MIT), 348 tests, 19 eligible modules.
  Verified: the full `ukemi try` cycle in the Docker sandbox. Week 2026-W51, run index 0 drew
  `csvkit/exceptions.py`, which has no mutation site: nothing is published, as the specification
  requires; run index 1 produced a valid exercise.
- Application with real business rules: still open. `vacanza/holidays` (MIT) is the first
  candidate; its suite size must fit Q-16. `pypa/packaging` was rejected by Q-16.

## Q-18: Product name (D1)

**Resolved by the owner:** the product is named **Ukemi**. Mapping from the specification's
working name: package and command `ukemi` (was `simulator` and `sim`), `.ukemi.yml`, `.ukemi/`,
`tests/_ukemi/`, secrets `UKEMI_*`, label `ukemi-exercise`, environment `ukemi`. The PyPI,
domain and trademark checks of D1 remain to be done before M2. See ADR-014.

## Q-19: Sampling temperatures and current Claude models

**Ambiguity.** Section 9.2 sets temperatures (0.7 for P1, 0.0 for P6, 0.2 otherwise). Current
Claude models (Claude Opus 5.5, Claude Sonnet 5.5 and later) and the Messages API version
2026-10-21 reject `temperature`, `top_p` and `top_k` with HTTP 400.

**What the code does.** The `Llm` port keeps the `temperature` argument. The Anthropic adapter
does not send it; depth is controlled with `output_config.effort` instead. The
OpenAI-compatible adapter (next step of M1) will send it.

**Proposed change (9.2).** "Temperatures: 0.7 for P1, 0.0 for P6, 0.2 otherwise, on providers that
accept sampling parameters. On Claude models, which do not, diversity for P1 comes from the
prompt (ask for five distinct ideas) and the review uses the same effort as the other calls."

## Q-20: 120-second timeout and long answers

**Ambiguity.** Section 9.2 sets 120 seconds per call. Current Claude models always think before
answering, and P2 and P3 return whole test files and diffs: a non-streaming call can exceed
120 seconds, and each timeout is retried twice, multiplying cost.

**What the code does.** 120 seconds by default, configurable on the adapter.

**Proposed change (9.2).** Measure on the bench in M1; if P2 or P3 time out, either raise the
timeout to 300 seconds or stream those calls.

## Q-21: Per-call nonce versus prompt caching

**Ambiguity.** Section 9.6 wraps repository content in delimiters carrying "a random per-call
nonce", and section 9.2 places the context pack first so providers cache it across the calls of a
run. A nonce that changes at every call changes the cached prefix, so nothing is ever reused.

**What the code does.** The context pack is wrapped with a nonce of at least 16 alphanumeric
characters drawn once per run; a pack that happens to contain it is refused.

**Proposed change (9.6).** "...in delimiters carrying a random nonce drawn once per run." The
nonce still cannot be guessed by repository content, and the prefix stays identical across the
calls of a run.

## Q-22: What the pre-call budget estimate counts

**Ambiguity.** Section 9.2 estimates a call as "characters divided by 4, times the configured
prices", without saying whether output tokens count. Counting input only lets a call start with
almost no budget left and overspend by its whole answer; NFR-03 says spend never exceeds the
budget.

**What the code does.** The estimate counts the input (characters divided by 4, rounded up)
plus `max_output_tokens` at the output price: the worst case. Failed calls are charged too.

**Proposed change (9.2).** "...an estimate (characters divided by 4 at the input price, plus
`max_output_tokens` at the output price) must fit..."

## Q-23: Format of the reference change returned by P3

**Ambiguity.** Section 9.3 has P3 return "a unified diff". Models often miscount the line numbers
of hunk headers, and a diff that does not apply fails check C1 for a formatting reason, wasting
the candidate.

**What the code does.** P3 (and later P7) return exact edits: a path, an `old_text` that must occur
exactly once in the current file (empty to create a file) and its `new_text`. Ukemi applies them
and builds the unified diff itself; the seal still stores a unified diff. A missing or ambiguous
snippet fails C1.

**Proposed change (9.3).** P3 returns "exact edits that Ukemi turns into a unified diff limited to
`sources`".

## Q-24: Similarity of titles in the idea filter

**Ambiguity.** Section 7.2 rejects ideas whose "normalized-title token overlap" with a past exercise
is above 0.6, without naming the measure.

**What the code does.** Titles are lower-cased and split into alphanumeric words; the overlap is the
Jaccard index (shared words divided by all distinct words).

**Proposed change (7.2).** "...(Jaccard index of their lower-cased words above 0.6)."


## Q-25: Timeout of one AI call on a self-hosted model

**Ambiguity.** Section 9.2 fixes 120 seconds per AI call, while sections 5.4 and 9.2 support
self-hosted OpenAI-compatible endpoints such as Ollama, and AC-10 measures open-weight models.
Prompts P2, P3 and P7 allow up to 16,000 output tokens: a model on a laptop writes about 10 to 50
tokens per second, so a valid answer can take several minutes, and each such call would time out
and then be retried twice for nothing.

**What the code does.** `ai.timeout_seconds` (default 120, from 10 to 1,800) sets the timeout of
one call for both providers. A configuration without the key behaves as the specification says.

**Proposed change (6.4 and 9.2).** Add a row to the table of 6.4: "`ai.timeout_seconds` | int |
120 | Timeout of one AI call; raise it for a self-hosted model on modest hardware". In 9.2:
"**Timeouts and retries:** `ai.timeout_seconds` (120 by default) per call; ..."

## Q-26: Reasoning of thinking models behind an OpenAI-compatible endpoint

**Ambiguity.** Section 9.3 gives each prompt a `max_output_tokens`, and section 9.2 treats an
answer cut at that limit as a failure. Open-weight thinking models (Gemma 4, Qwen 3 and others)
served by Ollama think before they answer by default, and their reasoning tokens count against
the same limit. In the first bench run with `gemma4:12b`, 5 calls of 7 were cut at
`max_tokens` and no candidate survived, although the answers themselves fit easily.

**What the code does.** `ai.reasoning_effort` (`none`, `minimal`, `low`, `medium` or `high`;
unset by default, allowed only with `openai_compatible`) is sent as the `reasoning_effort` field
of every request. Ollama maps `"none"` to thinking off. When the key is absent, requests are
unchanged.

**Proposed change (6.4 and 9.2).** Add a row to the table of 6.4: "`ai.reasoning_effort` | enum
or null | null | Reasoning effort sent to an OpenAI-compatible endpoint; `none` turns off the
reasoning of a thinking model". In 9.2, under the OpenAI-compatible adapter: "sends
`ai.reasoning_effort` when set".

## Q-27: Markdown fences around hidden test files, and the C2 reason

**Ambiguity.** Check C2 says every hidden test file "parses (`ast.parse`)", and section 9.2 says
an answer that does not validate gets one repair call. P2's answer can validate against its
output model while a file inside it does not parse: open-weight models often return each file as
a Markdown block (a line such as `` ```python `` before the code and `` ``` `` after it) inside
the JSON string. The first bench run with `gemma4:12b` lost its only candidate this way, and the
run report said only "a hidden test file does not parse", so the operator could not tell why
without the content, which logs never carry.

**What the code does.** Before any check, a fence wrapped around a whole file is removed: the
first line is three backticks with an optional language word, the last line is three backticks,
and nothing else surrounds them. A Python file cannot start with a backtick, so a file that
parses is never changed; prose around the fence, or a fence never closed, is left as is and
fails C2. The cleaned file is the one P3 sees, the sandbox runs and the seal stores. When a
file still does not parse, the C2 reason names the error class and the line (for example
"SyntaxError at line 1 of 2"), and says when line breaks look escaped, but quotes nothing.

**Proposed change (7.2, check C2).** "Every hidden test file parses (`ast.parse`), once a
Markdown code fence wrapped around the whole file has been removed, and is collected by pytest
once the reference is applied. A failure reports the error class and line only."

## Q-28: Keeping the AI inputs and outputs of a local try

**Ambiguity.** Section 13.2 forbids logging code, prompts, completions or test content, and the
run report gives only the stage, the check and a reason (section 10). That is right in CI, where
logs and artifacts are read by many people. It leaves an operator who runs `sim try` on their
own repository unable to see why a candidate was rejected: after the first bench run with
`gemma4:12b`, the only clue was "a hidden test file does not parse" (Q-27). The specification
says nothing about a local debugging aid.

**What the code does.** `ukemi try --keep-ai-io` writes every prompt and every validated answer
or provider error to files under `OUT/ai-io`, numbered in call order, and the context pack once
per distinct content. It writes files, never log records. The folder is emptied at the start of
the run, readable by its owner only (0700, files 0600), and a warning on standard error says it
holds repository code and hidden tests. The option is refused (exit code 2) when `CI=true` and
with `--type injected_bug`, which makes no AI call. An answer that fails validation is kept as
its error message only, because the adapters never pass the raw text up.

**Proposed change (12.2 and 13.2).** In 12.2, after the command table: "`sim try --keep-ai-io`
writes the prompts and answers of the run to `OUT/ai-io`, readable by its owner only, for an
operator debugging on their own repository; refused when `CI=true`." In 13.2, Logging: "Never
log secrets, code, prompts, completions or test content (the files of `sim try --keep-ai-io`
are not logs); a canary test enforces it."

## Q-29: Repairing a hidden test file that does not parse

**Ambiguity.** Section 9.2 allows one repair call when an answer does not validate against its
output model, but P2's output model does not require its files to parse, so a syntax error
(frequent with open-weight models) discards the whole candidate through C2. On the bench run of
`gemma4:12b` on the shop fixture, the only candidate was lost to a docstring opened with three
quotes and closed with one. The repair call also does not show the model its previous answer:
it repeats the prompt followed by the problems, so the model draws a new answer instead of
correcting the one it wrote.

**What the code does.** P2's output model requires every hidden test file, once a wrapping
Markdown fence is removed (Q-27, first, so that a fenced file never spends the repair call), to
parse. The error names the file by its position (`files.1.content`), the line and the parser
message, for example "SyntaxError at line 4 of 6: invalid syntax", never the offending line. The
repair call sends the previous answer back as an assistant turn, followed by the problems, for
every output model. An answer still invalid after it fails the stage with those problems in its
reason. C2 is unchanged and still checks every file. The run report counts repair calls per
stage (`repair_calls`); each AI stage runs one prompt, so the count is per prompt and per
candidate, and the bench can tell first-answer yield from yield after repair, which AC-10 needs.

**Proposed change (9.2, 7.2 and 11.5).** In 9.2: "P2's output model requires every file, once a
wrapping Markdown fence is removed, to parse; the error names the file, the line and the parser
message, never the code. The repair call sends the previous answer back as an assistant turn,
followed by the error." In 11.5, each stage gains `repair_calls`, the repair calls it made. C2
is unchanged.

## Q-30: Parameters refused by OpenAI's reasoning models

**Ambiguity.** Section 9.2 names OpenAI among the OpenAI-compatible endpoints, and section 9.3
gives every prompt a temperature and a `max_output_tokens`. OpenAI's reasoning models (the GPT-5
family and later) refuse the `max_tokens` parameter, asking for `max_completion_tokens`, and
accept no temperature but their default: each call would end in HTTP 400. Other endpoints
(Ollama, vLLM, Mistral) expect `max_tokens` and honour temperatures.

**What the code does.** Requests start as before. When the endpoint answers HTTP 400 naming
`max_tokens` or `temperature` in its error's `param` field, the adapter sends
`max_completion_tokens` instead, or leaves the temperature out, retries, and keeps that choice
for the rest of the run; the change is logged. Refused requests are not billed. A 400 naming any
other parameter is reported as is, without dropping structured output. The seal still records
the temperature of spec 9.3, which such a model did not apply.

**Proposed change (9.2).** Under the OpenAI-compatible adapter: "when the endpoint refuses
`max_tokens` or `temperature` by name, the adapter uses `max_completion_tokens` or the
endpoint's default temperature for the rest of the run, and logs it."

## Q-31: Output ceilings of reasoning models

**Ambiguity.** Section 9.3 gives each prompt a `max_output_tokens`: 8,000 for P1, 16,000 for P2,
P3 and P7, 4,000 for P4, P5 and P6. Reasoning models count their reasoning against the same limit
as the answer, and OpenAI advises reserving at least 25,000 tokens for both. With reasoning on,
P4 to P6 would be cut at `max_tokens`, which fails the call and discards the candidate (seen
with Gemma 4 on Ollama before Q-26). Claude models that think before answering face the same
limit.

**What the code does.** `ai.min_output_tokens` (from 1,000 to 128,000) raises every prompt's
ceiling to at least that value; the ceilings of 9.3 are never lowered. When it is unset and
`ai.reasoning_effort` asks for reasoning (anything but `none`), the floor is 25,000. Otherwise
the ceilings of 9.3 apply unchanged. The pre-call budget estimate uses the raised ceiling, so it
stays a worst case (Q-22).

**Proposed change (6.4 and 9.3).** Add to the table of 6.4: "`ai.min_output_tokens` | int or
null | null | Least output ceiling of any prompt; 25,000 when `ai.reasoning_effort` asks for
reasoning". In 9.3: "a prompt's `max_output_tokens` is raised to `ai.min_output_tokens` when that
is higher".

## Q-32: The client names a provider, not a model

**Ambiguity.** Section 6.4 makes the client write the whole `ai` section: provider, model, URL,
prices, and since Q-25, Q-26 and Q-31 a timeout, a reasoning effort and an output floor. Which
model to use, at which effort and price, is what Ukemi's bench measures; asking each client to
know it is the main friction of a first run, and a stale price in their file goes unnoticed.
Sections 6.4 and 7.4 also require `exercise_repository` and `seal.public_key`, which only the
GitHub flow of M2 reads: a local `try` or drill seals with a key it generates.

**What the code does.**

- `ai` takes three forms. A provider name, `ai: openai` (or `anthropic`), stands for its entry
  in `ukemi/ai_catalog.json`: URL, default model, reasoning effort, timeout and prices. A
  self-hosted OpenAI-compatible server, `ai: {url: ...}` (Ollama, vLLM, an internal gateway),
  gets a 900-second timeout and no price; its model is read from `/v1/models` (the only one
  served, or `ai.model` among several), and when the server gives a context window shorter
  than 65,536 tokens the run stops. The long form of 6.4 stays valid.
- Any catalog value can be set in the file. A model other than the catalog's takes none of the
  catalog's model values: its prices must be given, and no effort is assumed.
- The catalog is versioned by date. Each default model is chosen from a bench run, which the
  entry cites, and each price is dated and sourced from the provider's own page; the prices are
  in USD counted as EUR, which overstates the cost. A provider no bench has measured has no
  default model: `ai: anthropic` asks for `ai.model` and `ai.price_eur_per_mtok`.
- The key is read from `UKEMI_LLM_API_KEY`, or else from the provider's usual variable:
  `OPENAI_API_KEY` only for `ai: openai`, `ANTHROPIC_API_KEY` only for `ai: anthropic`, and
  only while `base_url` is that provider's own (same scheme, host and port), so that a key
  written for one host never leaves for another. A server named by its URL, or the long form
  `openai_compatible`, gets `UKEMI_LLM_API_KEY` alone. Every variable read leaves the
  environment.
- The run report gains `ai`: the provider, the model called, the models that actually
  answered, and the catalog version.
- `exercise_repository` defaults to `local/exercises` and `seal` is optional.
- `ukemi init REPO` writes a minimal file from what the repository says (Python version,
  sources, tests, install command) and asks one question, the provider, which it never picks.

**Proposed change (6.4, 7.4 and 11.5).** In 6.4: "`ai` is a provider name from Ukemi's AI
catalog, `{url: ...}` for an OpenAI-compatible server, or the object below; values the file
leaves out come from the catalog, or for a server from its `/v1/models`"; mark
`exercise_repository` and `seal.public_key` "required for the GitHub flow (M2)". In 11.5: add
`ai` to the run report. Add a short section on the catalog: versioned, one entry per provider,
default model from the bench, prices dated with their source.

## Q-33: An exercise id for each generation

**Ambiguity.** Section 7 defines the exercise id as `<ISO year>-W<ISO week>-<first 4 hex
characters of sha256(seed + module path)>`, and the seed as `<owner/repo>:<ISO year>-W<ISO
week>:<run index>`. Two generations of one repository, week and run index that draw the same
module therefore get the same id, although their tickets and hidden tests differ: on 11
December 2026, two exercises generated on boltons were both `2026-W50-2274`. A drill generates
its second exercise in advance (rule 2 of the pre-registration), so an answer to the first,
saved with the second, was accepted and judged against the second's hidden tests.

**What the code does.**

- The hash takes a nonce of 128 random bits drawn for each generation:
  `sha256(seed + module path + nonce)`. The format is unchanged. Two generations of one draw
  get two ids, unless the 4 hex characters collide, which happens once in 65,536 for a pair.
- Publishing the same generated exercise again is still a no-op (step 9). Generating again
  from the same draw makes another exercise, with another id.
- Since 4 hex characters cannot be unique by construction, a drill also ties each answer to
  the file it came from. The drill journal records the commit each participant's file
  carries; the script names it in `answer.json` (version 3, field `base`); `ukemi drill judge`
  refuses an answer whose commit this drill did not send to that participant. Answers written
  by older scripts (versions 1 and 2) name no commit and are checked by exercise id only.

**Proposed change (section 7).** "**Exercise id:** `<ISO year>-W<ISO week>-<first 4 hex
characters of sha256(seed + module path + nonce)>`, where the nonce is 128 random bits drawn
for each generation, for example `2026-W51-a1b2`. Two generations of one draw are two
exercises with two ids; publishing the same exercise again stays a no-op."

## Q-34: A ticket that says what, not where or how

**Ambiguity.** Section 9.3 asks P4 for a ticket with "context, expected behaviour, acceptance
criteria, constraints", and the rubric of 9.4 checks that it does not reveal the implementation
(R6). Neither forbids a ticket that names the module or the function to change, or that walks
through the algorithm; P4 v1 forbade file paths only. On the pilot repository, the tickets said
where to intervene and nearly described the algorithm, so an exercise no longer tested
knowledge of the code, which R5 and the product's purpose ask for. R1, meanwhile, requires that
everything the hidden tests check can be inferred from the ticket and the code: the ticket must
give the interface the tests call.

The two meet when the tests import a public name the code does not define yet: from the code
alone, a developer cannot know which module must export it, and naming the module contradicts
"never where". The code resolves it in favour of R1: the import path of such a new public name is
part of the interface, and nothing more about where it lives.

**What the code does.**

- P4 v2 writes the ticket as a colleague or a product manager would: the need and why, the
  expected behaviour from outside, acceptance criteria, constraints, and the public interface
  the hidden tests call (names, parameters and defaults, return values, exceptions; the import
  path of a public name not defined yet). It never names the file or module to change, an
  internal function, class, method, variable or helper, nor a test, and never describes the
  approach (algorithm, data structure, steps, code).
- P6 v2 adds R7, no hint, scored before the verdict: 1 when the ticket names the file, module
  or internal code to change or describes the approach, 2 when it only narrows down the area or
  the approach, 3 when it gives the need and the public interface only. The rule of 9.4 is
  unchanged (every criterion at least 2), so a ticket scored 1 is rejected (check C10).
- P6 v2 also sizes R5 for a Python developer who knows the code base, "without any AI tool",
  because the drills run without an assistant (hypothesis A); 9.4 and P6 v1 say "using AI
  tools". `bench/rubric.md` keeps the wording of 9.4 for R5 until this is decided.
- `bench/rubric.md`, the human version of the rubric, gains R7, so that P6 can still be compared
  with human reviewers (H1).
- The gate of 9.5 could not be applied: the golden set does not exist yet. The new versions have
  not been compared with v1 either: no AI key is available where the code was written, and the
  comparison on three generations on boltons is left to the product owner.

**Proposed change (9.3, 9.4 and 9.5).** In 9.3, P4 returns "a ticket in Markdown that states
the need, the expected behaviour and the public interface the hidden tests call (names,
parameters, return values, exceptions; the import path of a public name the code does not define
yet), acceptance criteria and constraints; it never names the module or internal code to change,
nor the approach". In 9.4, add "R7 | No hint | Does the ticket leave the developer to find where
and how to change the code? The public interface the tests call is not a hint.", and make R5
"Is it doable in the target time by a Python developer who knows the code base, without any AI
tool, while still requiring an understanding of the module?", in `bench/rubric.md` too. In 9.5, state
that until the golden set exists, a new prompt version is compared with the previous one on at
least three generations of a bench repository, read by a human.
## Q-35: A local HTML report of who knows the code

**Ambiguity.** The specification has one report: `sim report` (8.8) writes `MASTERY.md` in CI
from drill results, per module, with cells of at least 3 participants, mirrored to a pinned
issue (FR-10). The January buyer conversations need something else: a single page, generated
locally on a repository, that says which parts of the code the current team still knows, even
before any drill. That command, `ukemi report REPO [--drills DIR ...] [--team FILE] --out
report.html`, raises five questions the specification does not answer.

1. **Scope.** It is in no milestone: M1 is the exercise engine, M2 the GitHub delivery (16.1),
   and the project's rule is not to start the next milestone before its gate.
2. **Estimating from authorship.** Section 1.1 states that knowledge metrics based on
   authorship break when agents write the code. The report still estimates from git, because a
   first report on a repository without drills must say something.
3. **Privacy.** Section 1.4 and SEC-14 allow module-level aggregates of at least 3 participants
   only. The estimate computes a value per person (degree of authorship, retention) and shows,
   per module, how many team members know it, which can be 0, 1 or 2; in a small team, git
   history can tell who that one person is. The team file holds names and e-mails.
4. **Measurement.** Section 8.8 computes a plain pass rate and a four-week trend. The report
   lets a pass fade with time, counts each participant's most recent exercise on a module, and
   leaves out exercises whose end survey says an assistant was used, as the drill survey
   promises.
5. **Unverified parameters.** The coefficients 1.098, 0.164 and 0.321 and the absolute threshold
   3.293 of the degree of authorship come from secondary sources; the half-life of 45 days is
   attributed to Krüger et al. (ICSE 2018) but was not checked against the paper's figures; the
   list of agent identities is to check against each vendor's commit format; the Agent Trace
   specification could not be read. The two papers and the Agent Trace repository were not
   reachable from the development environment.

**What the code does.** Nothing yet: `docs/knowledge-model.md` defines the model and its
formulas, `docs/report-design.md` the page and the exact text of each element, before any code.
On the questions above, the design takes these positions:

1. The report is demo tooling outside the milestone gates, by decision of the product owner.
2. The estimate removes every change written by an agent (Git AI notes, `Co-authored-by`
   trailers, agent authors), is drawn hatched, and gives way to measurement as soon as a module
   has 3 participants.
3. Per-person values exist only in memory and are never written; the page shows counts only,
   never a name, an e-mail, a login or a pseudonym, which a test checks; the team file is read,
   never copied. Counts of 0, 1 or 2 people are shown for the estimate, because "one person
   knows it" is the point of a bus factor.
4. The measurement is as in item 4, with cells of at least 3 participants as in 8.8.
5. The unverified values are parameters, listed with their status in knowledge-model.md
   section 10; Agent Trace is not read until its specification is checked.

**Proposed change (1.4, 4, 8 and 16).**

- In 4, add FR-12: "As a reader, I see in one local page which modules the current team still
  knows, estimated from git and measured by drills; no names, only counts."
- In 8, add section 8.9, "Local report (`sim report --html`)", pointing to the two documents.
- In 1.4, add: "Values computed per person while estimating from git exist only in memory and
  are never stored or shown; the estimate shows counts of people per module, which may be
  under 3."
- In 16.3, list the local report as demo tooling, outside the milestone gates.
- Decide whether the estimate may show "1 person knows it", or only "fewer than 2".

**Decided (11 December 2026).** The product owner decided:

- The report stays outside the milestones, as demo tooling; the specification says so (16.1).
- "1 person knows it" is shown for the estimate from git, never for drills, which keep the
  threshold of 3 participants; the specification says so (1.4).
- The degree-of-authorship coefficients and thresholds, and the half-life of 45 days (a memory
  strength of 65 days), are confirmed in the papers. Agent Trace v0.1.0 does not fix where
  traces are stored: they are read only where found. The list of agents stays configurable, and
  the command names the trailers it does not recognise.
- The estimate cannot classify a module "nobody knows" while one of its authors is on the team;
  forgetting lowers it by one step at most (knowledge-model.md, 3.3).

## Q-36: The CTO report by area, version 2

**Ambiguity.** The report of Q-35 shows the knowledge of each file on a treemap. A CTO asks
another question: if one person is missing tomorrow, do the critical areas hold? Where should
they act, and why does Ukemi say so? The specification describes neither areas, nor an
architecture view, nor a file view.

**Decision (product owner, 11 December 2026).** The product owner's brief for version 2 is the
decision, recorded in three places:
- **The views:** `docs/report-design.md`, version 2, holds the four views (overview,
  architecture, area, file), their exact texts and the visual system.
- **The area layer:** `docs/knowledge-model.md`, section 12, holds the areas, key authors, proven
  people, the continuity verdict, fixes, entry points, side effects, signals and the map.
- **One file:** ADR-016 records that the report stays one file, with a view per area and per
  file.

The module model (sections 1 to 9 of knowledge-model.md) does not change. Two keys join
`.ukemi.yml`, `areas` and `not_critical`; the table of section 6.4 of the specification gains
them in the configuration's pull request.

**Deviations from the mockups.** The brief's seven mockups show the hosted product of tomorrow.
The report is a file that `ukemi report` computes locally, so:

- **Demo data:** the orders, venues, bank, "payments-platform", "team of 14" and the dates are
  all computed.
- **Header:** `{repo}, team of {k}. {date}.`, instead of "…, demo data. Updated …".
- **"What Ukemi did, this month, without anyone asking"** becomes `Last 30 days`, fed by the
  drills and by what they changed: locally, Ukemi starts nothing by itself.
- **"Needs you":** promises such as "Ukemi has already invited 3 people" go; actions come from
  rules.
- **"Confirm" and "Not critical" buttons:** a static file can record nothing. They become a
  fold that shows the line to add to `.ukemi.yml`, with a `Copy` button.
- **"Can step in during an incident":** showing names, even with consent, needs a decision of
  the specification (consent, withdrawal, works council). It is out of scope; the area view's
  right column shows `Why it must not fail` instead.
- **Drill timeline:** the mockup colours a drill taken by 2 people, which reveals their result.
  - Every dot is neutral, with the number of participants only (decision 1 below).
  - No drill is shown as planned.
  - "Drills, each replaying a real hotfix" becomes `Drills on {area}`: real fixes are not
    replayed yet.
- **Footer:** "Generated in your own CI… Monthly PDFs…" gives way to the local sentence.
- **"Hotfixes, 90 days":** git cannot tell a hotfix from an ordinary fix. The column becomes
  `Fixes and reverts, 90 days`.
- **Map:**
  - the outside elements (trading venues, price feeds, bank) become categories read from the
    imported libraries (Database, Payment services…);
  - "The order path" becomes `Path from an entry point`;
  - positions are computed.
- **File view:**
  - "What breaks with it" becomes `What depends on it`, because an import does not prove a
    failure;
  - "The last author left on 31 July" becomes `the last one changed it on {date}`, because a
    person's leaving date is unknown, only their last change.
- **First report:** "Run the first drill on order routing" can start nothing, and `ukemi drill
  new` cannot aim at an area (Q-37). It becomes an item of `Needs you`, with the command to
  copy.
- **"26% of the critical code is proven, up 17 points":** reworded and defined (report-design.md,
  overview).
- **Map bands:** their background `#f8f9fb` becomes PANEL, to keep the palette short.
- **An area without a drill result** shows its estimate everywhere, in grey, followed by
  `, probably`. The overview mockup wrote "Not measured" where the first-report mockup showed the
  estimate.

**Decided (11 December 2026).** The brief left four points, which the product owner settled.

1. **Counts that can be subtracted.**
   - **The problem.** Every count of passes met the threshold of 3, but the brief published
     overlapping counts on the same attempts: per area over 90 days, per drill, per file, and
     from one month to the next. Two of them could differ by one person. For example, `1 of 4`
     on an area and `1 of 3` on one of its drills tell that the fourth person failed.
   - **The decision.** Neither complementary suppression nor the risk accepted as it is: the
     overlaps are removed at the source, since the brief created them.
   - **Where pass counts appear.** Counts of passes (`{p} of {n} passed`, `proven`) exist at one
     level only, the area, over 90 days.
   - **Drill timeline.** It shows the number of participants only, with neutral dots: no colour,
     no `{p} passed`.
   - **File view.**
     - No `{p} of {n}` at all: the measured state, its Harvey ball, is enough.
     - The measured titles become `Drills show nobody on the team knows {file}.` and
       `Drills show {file} is {state}.`, the state in lower case.
     - The `Drills` block becomes `{e} exercises on this file, {n} participants.`
   - **"Last 30 days."** It lists the drills with their number of participants only.
     "{Area} now has {proven} proven people, up from {old}" is removed.
   - **The privacy test.** It checks that a count of passes appears only in the elements of an
     area.
   - **Known limits that no rule of the page closes:**
     - A unanimous result speaks for each person: `0 of 4` tells whoever knows the four that all
       of them failed.
     - Two reports, generated before and after one person's drill, differ by that person's
       result.
     - The organiser of a drill already sees each verdict in `ukemi drill status`.
   - **What will close them.** The hosted version will close the first two with monthly
     snapshots generated by Ukemi alone, and raw results that never leave Ukemi. ADR-009 records
     these limits in its consequences.
2. **The key of a declared area.**
   - `display_path` is the folder its modules share, or its module's path when it has only one.
   - The lines to copy, to confirm or dismiss it, are all the globs of its `paths`. With
     `["src/desk/risk/**", "src/desk/limits.py"]`, the shared folder would give `src/desk/**`
     and confirm the whole package.
   - Since the first area that matches wins, a glob that also covers modules of an area declared
     before it loses them, and the command names it in its output.
3. **A declared area that matches no module** is left out of the page, and the command names it
   in its output.
4. **What participants are told.**
   - **The problem.** The participant's script and the exercise page say "Nothing is graded: we
     are testing the exercise, not you." That will be false as soon as drills feed the report.
   - **Proposed text:** in `templates/drill_exercise.sh.j2`, `templates/exercise_pilot.md.j2` and
     `docs/drill-journey.md`, replace that sentence with:

     > Your result is not a grade. It counts only in your team's totals: the number of people
     > who passed a drill on an area, shown once 3 people or more have taken one there, never
     > with a name. The person running the drill sees each result, and if everyone on an area
     > passes, or everyone fails, the totals show it.

   - **When.** It must be in place before any drill at a client. It is not part of the report's
     work, and is not coded there.

**Decided (found while building 12.3).**

5. **The greedy truck factor can say an area holds when one person would do.**
   - **The problem.** 12.3 removed key authors greedily, as Avelino et al. do, and asked for
     the property "adding a team author never lowers `tf`". The greedy count broke it: on
     20 000 random areas, there were 234 counterexamples.
   - **The cause.** The greedy count can count too many people, which errs towards `Holds`.
   - **Example.** Take 10 files:
     - 4 have no team author;
     - P alone wrote 2;
     - Q and R together wrote the other 4.

     The greedy count removes Q, then R, and gives 2. Yet P's departure alone leaves 6 files
     of 10 without an author.
   - **Decision (product owner, 11 December 2026):**
     - `tf` is the size of the smallest set of 0, 1, 2 or 3 team members whose departure leaves
       more than half of the area's files without an author.
     - Only the authors of a file with at most 3 team authors are tried.
     - When no set of 3 is enough, `tf` is "more than 3".
     - The monotony property stays.
   - **On the page:**
     - "more than 3" shows as 3 grey figures and `+1`, with the note `More than 3 key authors
       on the team`;
     - the area view's title ends `Git counts more than 3 key authors on the team.`;
     - "How this report is made" names the exact count.

**Noted, not changed (product owner, 11 December 2026).**

6. **S4 fires almost everywhere on a command-line repository.**
   - **The observation.** On Ukemi, `cli.py` is an entry point and imports nearly every area,
     so "A file with an entry point imports it" holds for most of them. Of the 5 areas Ukemi
     suggests, several rest partly on that signal; a sixth, Application, has two signals too
     and is left out only by the cap of 5.
   - **Why it matters.** S4 is meant to find the code a request goes through. On a
     command-line tool, the one entry point reaches everything, so the signal separates
     nothing.
   - **For now.** Nothing changes. The signal is to be recalibrated on a real web service
     repository, where routes are many and each reaches part of the code.

## Q-37: A drill on chosen paths

**Ambiguity.** The report's actions name areas: "run a drill on order routing". `ukemi drill
new` chooses the module itself, by the selection weights (critical paths weigh three times
more), and cannot be aimed.

**What the code does.** Nothing: the report shows `ukemi drill new --for <logins>`, with no
aim, and says that critical paths weigh more.

**Proposed change (FR-03 and 7.x).** Add `--paths GLOB` to `ukemi drill new`, repeatable.
- **Selection:** the candidate modules are only those that match one of the globs, after the
  usual filters (sources, `exclude`, tests, cooldown); the weights are unchanged among them.
- **No match:** when no candidate matches, the command fails before any AI call, naming the
  option.
- **Report:** it can then give `ukemi drill new --paths "src/desk/routing/**"` for an area.

Not implemented until decided.
