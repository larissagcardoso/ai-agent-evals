# AI Agent Evals

[![evals](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml/badge.svg)](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml)

How do you test an agent that can give a different answer every time?

This Python project evaluates a **customer-support agent for a home-services marketplace**.
Each reply includes an intent, a service, a human handoff flag and a message for the
customer. The runner checks those fields, asks a second model to grade the reply
and measures how often each scenario passes.

[Quick start](#quick-start) · [Architecture](#system-architecture) · [Results](#example-results) · [Documentation](#documentation)

## Quick start

Use Python 3.10 or later and run the commands from the repository root.
The test suite uses fake clients and needs no API key.

```bash
uv sync --locked --extra dev
uv run --no-sync pytest -q
```

For paid model calls, [configure your provider](docs/configuration.md) and
[start with one case](docs/running-evals.md#live-evaluations).

## Documentation

| Guide | What you will find |
|---|---|
| [Architecture](docs/architecture.md) | Components, client interface and project layout |
| [Evaluation strategy](docs/evaluation-strategy.md) | Execution flowchart, scoring, calibration and new cases |
| [Configuration](docs/configuration.md) | API keys, models, prompts and business rules |
| [Running evaluations](docs/running-evals.md) | CLI examples, costs, reports, exit codes and GitHub Actions |
| [Troubleshooting](docs/troubleshooting.md) | Failed cases, calibration errors and missing reports |

## System architecture

The [evaluation runner](evals/runner.py) connects the agent under test to
independent QA checks. The diagram shows which components each layer uses.
For the order of decisions in a single run, see the [evaluation flow](docs/evaluation-strategy.md#evaluation-flow).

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

## How scoring works

1. **Deterministic checks** validate the JSON, intent, service, handoff, language, price promises and length.
2. **An LLM judge** grades eligible replies against the case rubric. The agent never sees the expected answer.
3. **Each case must pass** its own threshold. By default, ordinary cases require 4/5 samples and critical cases require 5/5.

## Example results

In a December 2026 run, the judge agreed with all 22 calibration labels.
Each agent handled five samples per case across ten cases.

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

The [GitHub Actions workflow](.github/workflows/evals.yml) runs offline tests on
Python 3.10 and 3.12 for every push and pull request. Paid comparisons run
manually and their reports are retained for 30 days.

## Roadmap

- Track per-case regressions across prompt and model versions.
- Rerun uncertain results with larger samples.
- Evaluate multi-turn conversations.

See the [proposed improvements](docs/evaluation-strategy.md#proposed-improvements)
for details. Today, you can [save separate reports](docs/running-evals.md#reports-and-exit-codes)
for manual comparison.
