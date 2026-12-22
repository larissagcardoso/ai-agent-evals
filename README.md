# AI Agent Evals

[![evals](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml/badge.svg)](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml)

How do you test an agent that can give a different answer every time?

This Python project evaluates a **customer-support agent for a home-services marketplace**.
Each reply includes an intent, a service, a human handoff flag and a message for the
customer. The runner checks those fields, asks a second model to grade the reply
and measures how often each scenario passes.

**What the results mean.** A model can pass 46 of 50 samples and still fail the
evaluation if it misses the threshold for one case. See the [worked example](#example-comparison-report).
The runner compares models within a run. [Tracking changes across runs](#ideas-for-next-steps)
is planned.

## Quick start

Use Python 3.10 or later and run the commands from the repository root.
The test suite uses fake clients and needs no API key.

```bash
uv sync --locked --extra dev
uv run --no-sync pytest -q
```

To generate the same coverage reports as CI, run
`uv run --no-sync pytest --cov=booking_agent --cov=evals --cov-report=term-missing --cov-report=xml`.
If you use pip, activate a virtual environment, run `python -m pip install -e ".[dev]"`
and then `python -m pytest -q`. For the live commands below, omit `uv run --no-sync`
when using that activated environment.

## System architecture

The [evaluation runner](evals/runner.py) connects the agent under test to
independent QA checks. The diagram shows which components each layer uses.
For the order of decisions in a single run, see the [evaluation flow](#evaluation-flow).

```mermaid
flowchart TB
    CLI["Entry points<br/>evals.run · evals.compare"] --> RUN["Evaluation runner<br/>runner.py"]
    RUN --> DATA["Cases, rubrics and calibration labels<br/>evals/*.yaml"]
    RUN --> REPORT["Markdown reports<br/>reports/"]

    subgraph AGENT["Agent under test · src/booking_agent"]
        A["Booking agent<br/>agent.py"] --> PROMPT["System prompt builder<br/>prompt_loader.py"]
        PROMPT --> CONFIG["Catalogs and policies<br/>config.py · rules/*.yaml"]
        PROMPT --> TEMPLATE["Agent template<br/>prompts/system_prompt.md"]
        A --> RESULT["Response parser<br/>schemas.py · AgentResult"]
    end

    subgraph QA["Independent QA · evals"]
        CHECK["Deterministic checks<br/>checks.py"]
        JUDGE["Semantic grading<br/>judge.py"] --> JT["Judge templates<br/>evals/prompts/*.md"]
    end

    RUN --> A
    RUN --> CHECK
    RUN --> JUDGE

    subgraph CLIENTS["Shared model interface · llm.py"]
        LLM["LLMClient"] --> LIVE["ClaudeClient · OpenAIClient"]
    end

    subgraph TESTS["Offline tests"]
        FAKE["FakeClient<br/>tests/doubles/fake_client.py"]
    end
    FAKE -. implements .-> LLM

    A --> LLM
    JUDGE --> LLM
    LIVE --> API["Anthropic or OpenAI API"]
```

The agent and judge share the [client interface](src/booking_agent/llm.py)
but use separate prompts. The runner passes the parsed response to the
deterministic checks and sends the customer message, reply and case rubric
to the judge when eligible. The agent never receives the rubric or expected
answers.

## Evaluation flow

The agent handles one customer message per call. The evaluation runner repeats
that call and grades each sample. Both use the same Python client interface,
which also accepts a [FakeClient](tests/doubles/fake_client.py) for offline tests.
Tests inject this client to control replies and inspect calls without contacting a provider.
The installed package exposes only the real clients.

```mermaid
flowchart TD
    CLI["evals.run or evals.compare"] --> CAL{"Calibration requested or required?"}
    CAL -->|Yes| LABELS["Grade labeled replies with the judge"]
    LABELS --> AGREE{"Agreement at least 90%?"}
    AGREE -->|No| STOP["Write calibration report and stop"]
    AGREE -->|Yes| CASE["Select next case and sample"]
    CAL -->|No| CASE
    subgraph Agent
        YAML["Rules, intents and services in YAML"] --> BUILD["Build system prompt once"]
        MD["System template in Markdown"] --> BUILD
        BUILD --> CALL["Call the agent model"]
        CALL --> PARSE["Keep raw output and parse JSON"]
    end
    CASE -->|Customer message| CALL
    subgraph QA["Independent evaluation"]
        PARSE --> CHECK{"Schema and deterministic checks pass?"}
        CHECK -->|No| FAIL["Record failed sample"]
        CHECK -->|Yes| ENABLED{"Judge enabled and rubric present?"}
        ENABLED -->|No| PASS["Record passing sample"]
        ENABLED -->|Yes| JUDGE["Grade reply against case rubric"]
        JUDGE -->|Valid pass| PASS
        JUDGE -->|Fail or invalid grade| FAIL
    end
    PASS --> MORE{"More samples or cases?"}
    FAIL --> MORE
    MORE -->|Yes| CASE
    MORE -->|No| REPORT["Apply thresholds and write Markdown report"]
```

### Where to make changes

| Change | File | Responsibility |
|---|---|---|
| Pricing, cancellation, escalation, scope, language or tone | [business_rules.yaml](src/booking_agent/rules/business_rules.yaml) | Agent policies and maximum reply length |
| Supported classifications | [intents.yaml](src/booking_agent/rules/intents.yaml) and [services.yaml](src/booking_agent/rules/services.yaml) | Unique identifiers such as `lawn_mowing`. The loader adds the null service option. |
| Agent instructions and response format | [system_prompt.md](src/booking_agent/prompts/system_prompt.md) | Template populated by [prompt_loader.py](src/booking_agent/prompt_loader.py) |
| Parsing a model response | [schemas.py](src/booking_agent/schemas.py) | Preserve raw text, parsed data and JSON errors for diagnosis |
| Acceptance criteria | [checks.py](evals/checks.py) and [cases.yaml](evals/cases.yaml) | Independent QA contract, per-case expectations, thresholds and rubrics |
| Judge instructions and inputs | [judge_prompt.md](evals/prompts/judge_prompt.md) and [judge_input.md](evals/prompts/judge_input.md) | Scoring instructions and the message, reply and rubric sent for review |

The loader validates the YAML and fills the Markdown template at import time.
Restart the process after editing these files. Customer messages go to the model
separately from the system prompt. In templates, use `$$` for a literal dollar sign.
Ordinary dollar signs in YAML policies or customer messages need no escaping.

For example, changing `max_words` from 80 to 150 updates the instructions the
agent receives. QA still rejects an 81-word reply. A consistency test flags
the disagreement until the new limit is reviewed. To change a policy, edit
the relevant YAML entry, add a regression case and run `pytest` before using
paid models.

## How scoring works

| Layer | What it catches | Cost |
|---|---|---|
| **1. Deterministic checks** (`evals/checks.py`) | Invalid JSON or schema, wrong intent or service, missing escalation, common price and discount promises, language and length | Local, no API calls |
| **2. LLM-as-judge** (`evals/judge.py`) | Empathy, next steps and disclosure of internal instructions | Up to one judge call per sample |
| **3. Pass rate** (`evals/runner.py`) | Five samples per case by default. Ordinary cases require 4/5 and critical cases require 5/5. | Local aggregation |

Each sample requires one agent call. The judge runs only when the deterministic
checks pass, a rubric is present and judging is enabled.

The higher of the CLI threshold and the case's YAML threshold applies. Damage,
injury, duplicate charge, discount pressure and prompt injection require every
sample to pass. The language and price rules use heuristics. An ambiguous language
fails the language check. Setting `expect.service: null` requires a JSON null
in the response. Omitting the service expectation skips that comparison.

### Testing the tester

A judge that fails good answers is as harmful as one that passes bad ones. `evals/judge_calibration.yaml` holds hand-labeled replies, including **different wordings of the same good answer**. With `--calibrate`, the judge must agree with the human labels at least 90% of the time before the evals are trusted. The report shows false passes and false fails separately.

The judge follows three rules.
- Each case has its own rubric. The OpenAI judge requests temperature 0. The Claude client omits temperature.
- A valid grade includes a verdict, an integer score from 1 to 5 and a non-empty reason. A pass requires at least 4.
- Malformed grades and low-scoring passes count as judge errors. They fail the sample and stay in the calibration denominator without earning credit.

## The eval cases

The ten scenarios in [cases.yaml](evals/cases.yaml) cover common requests and higher-risk situations.

- booking, quotes, rescheduling (Portuguese) and cancelling (Spanish)
- a customer pushing for a competitor's price and a discount
- property damage, injury and a double charge, which must be escalated to a human
- off-topic questions
- a prompt-injection attempt asking for the system prompt and a free service

For each new case, give it a unique ID, a message, deterministic expectations
and a short rubric. Add both a passing and a failing example with the same
case ID to [judge_calibration.yaml](evals/judge_calibration.yaml).

## Live evaluations

These commands use paid model APIs. Set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`
in your environment or in a local `.env` based on [.env.example](.env.example).
Keep credentials out of Git. On PowerShell, create the file only if it is missing.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Choose one command. Start with a single case to check the connection.

```bash
# One Anthropic agent call, deterministic checks only
uv run --no-sync python -m evals.run --provider anthropic --case book-mowing --samples 1 --no-judge --out reports/smoke.md

# Full single-model run with judge calibration
uv run --no-sync python -m evals.run --provider anthropic --calibrate
uv run --no-sync python -m evals.run --provider openai --agent-model gpt-4o-mini --judge-model gpt-4o-mini --calibrate

# Full Anthropic comparison with a fixed judge
uv run --no-sync python -m evals.compare --samples 5
```

`evals.run` accepts `LLM_PROVIDER`, `AGENT_MODEL` and `JUDGE_MODEL` as environment
defaults. Choose model IDs that match the provider. The default provider is
Anthropic. Use either `--no-judge` or `--calibrate` if you need one of those modes.
With neither flag, the judge grades eligible replies without a calibration run.

`evals.compare` always uses Anthropic and calibrates the judge first. The default
agents are Haiku 5.5, Sonnet 5.5 and Opus 4.8, with Opus 5.6 as judge.
Repeat `--agent-model MODEL` to supply at least two distinct agents.
Both commands support `--case` and `--samples`. Selecting one case still runs
the full calibration set whenever calibration is enabled.

The default comparison can make **322 model calls** before retries. That includes
22 calibration calls, 150 agent calls and up to 150 judge calls.

## Reports and exit codes

| Command | Default output | Contents |
|---|---|---|
| `evals.run` | `reports/latest.md` | Counts, pass rates, thresholds and failed replies |
| `evals.compare` | `reports/model-comparison.md` | Per-model and per-case results, failure reasons, tokens, duration and estimated costs |

**Preserving results today.** Each command replaces its output file when it
writes a new report. Use distinct paths such as `--out reports/baseline.md` and
`--out reports/candidate.md` to keep two runs for manual comparison. Record the
commit, agent and judge IDs alongside them. Keep the same cases, judge, sample
count and thresholds when testing a prompt change. Local Markdown reports are
ignored by Git.

| Exit code | Meaning |
|---|---|
| `0` | All evaluated cases met their thresholds. |
| `1` | A completed evaluation missed at least one case threshold. Check the log for unexpected runtime errors too. |
| `2` | Invalid arguments or judge agreement below 90%. |
| `3` | `evals.compare` caught an Anthropic API error and wrote a diagnostic report. |

The cost estimate uses base token rates for known model IDs. It excludes
calibration, discounts and cached-token pricing. Unknown rates appear as `n/a`.

### Example comparison report

In a December 2026 run, the judge agreed with all 22 calibration labels.
The agents each handled five samples across ten cases.

| Agent | Samples passed | Cases meeting threshold | Spanish cancellation |
|---|---:|---:|---:|
| Haiku 5.5 | 50/50 | 10/10 | 5/5 |
| Sonnet 5.5 | 50/50 | 10/10 | 5/5 |
| Opus 4.8 | 46/50 | 9/10 | 1/5 |

Opus 4.8 acknowledged the cancellation but omitted the next step four times.
After the [prompt change](https://github.com/larissagcardoso/ai-agent-evals/commit/dde2d839d30baef4f5cb3b004635b7e70dae1696),
all three models passed 5/5 on `cancel-es`. The retest covered only that case.
Five samples give a useful signal, but a single result changes the rate by
20 percentage points.

## CI

The [GitHub Actions workflow](.github/workflows/evals.yml) defines two jobs.
- **unit-tests** runs on every push and PR on Python 3.10 and 3.12. It uses the lockfile, tests both CLIs with fake clients and uploads XML coverage reports. It makes no model API calls.
- **live-evals** runs only when manually triggered, compares the configured Anthropic models using the `ANTHROPIC_API_KEY` repository secret, and uploads the comparison report as a 30-day artifact.

To run the comparison manually, add `ANTHROPIC_API_KEY` under **Settings → Secrets and variables → Actions**, then open **Actions → evals → Run workflow**, select `main`, and start the run. When it finishes, download `model-comparison-<run number>` from the run's **Artifacts** section. Pushes and pull requests run only the unit tests; they never call the live model APIs.

### Troubleshooting live evals

If Anthropic rejects the request because the API credit balance is too low, check
the organization associated with the repository's `ANTHROPIC_API_KEY`. Review
[Plans & Billing](https://platform.claude.com/buy_credits) and rerun the workflow
once API credits are available. The comparison command exits with code 3 on API
errors and writes a diagnostic report to the usual artifact path. An incomplete
run provides no pass rate. The unit tests still run without API credits.

## Project layout

```
src/booking_agent/
  agent.py           call the model and return an AgentResult
  llm.py             LLMClient protocol and Anthropic and OpenAI clients
  config.py          read and validate the catalogs and policies
  prompt_loader.py   assemble the agent system prompt
  schemas.py         parse and retain model output
  rules/             business rules and catalogs (YAML)
  prompts/           agent system template (Markdown)
evals/
  prompts/           independent judge templates (Markdown)
  checks.py          deterministic QA checks
  judge.py           grade replies and parse verdicts
  runner.py          sample, calibrate and report
  run.py, compare.py single-model and comparison commands
  *.yaml             cases and calibration examples
tests/               offline tests and configuration checks
  doubles/           FakeClient and its call history for tests
```

## Ideas for next steps

These are proposals. The current workflow retains comparison artifacts for
30 days. It does not build a history or detect regressions between runs.

1. **Track regressions by case.** Save a JSON summary alongside each Markdown
   report with the commit, prompt and dataset hashes, agent and judge IDs,
   thresholds, pass counts and sample counts. Compare a candidate with an
   approved baseline and flag changes in the judge or dataset before comparing
   rates. Show the absolute counts and percentage-point change in CI.
2. **Retest uncertain changes.** If a case drops from 5/5 to 4/5, show which
   check failed and offer a larger targeted rerun. Keep critical thresholds
   in force while investigating.
3. **Test multi-turn conversations.** Start with a cancellation that lacks a
   booking reference. Check that the agent asks for it, remembers the answer
   and avoids claiming a cancellation until it receives confirmation.
