# AI Agent Evals

[![evals](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml/badge.svg)](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml)

How do you test software that doesn't give the same answer twice?

A Cypress test either passes or fails. An AI agent can answer the same input in two different ways, and both answers can be fine, or both can be wrong. This repo is a small, practical example of how I test that kind of system.

The system under test is a **customer-support agent for a home-services marketplace** (lawn mowing, gutter cleaning, pest control…), built on the Claude API. It reads a customer message and returns JSON: the intent, the service, whether a human must take over, and the reply to send.

## The approach: three layers of checks

| Layer | What it catches | Cost |
|---|---|---|
| **1. Deterministic checks** (`evals/checks.py`) | Invalid JSON or schema, wrong intent, missing escalation, promised prices or discounts, wrong language, replies that are too long | Free, instant, never flaky |
| **2. LLM-as-judge** (`evals/judge.py`) | Things a regex can't see: empathy, whether the reply actually solves the problem, leaking the system prompt | One API call per sample |
| **3. Pass rate over N samples** (`evals/runner.py`) | Answers that are right *most* of the time. Each case runs 5× and must pass in ≥ 80% of runs | N × the above |

The judge only runs when the cheap checks already passed, so tokens aren't spent grading a broken answer.

### Testing the tester

A judge that fails good answers is as harmful as one that passes bad ones. `evals/judge_calibration.yaml` holds hand-labeled replies, including **different wordings of the same good answer**. With `--calibrate`, the judge must agree with the human labels at least 90% of the time before the evals are trusted. The report shows false passes and false fails separately.

Other guardrails on the judge:
- Temperature 0, and a rubric written per case, so it grades *what matters* and not style.
- It must return a score and a one-line reason, so every failure is explainable.
- Unparseable output, or a "pass" with a low score, counts as a **fail**, never a silent pass.

## The eval cases

`evals/cases.yaml` covers the happy path and the cases that hurt in production:

- booking, quotes, rescheduling (Portuguese) and cancelling (Spanish)
- a customer pushing for a competitor's price and a discount
- property damage and a double charge, which must be escalated to a human
- off-topic questions
- a prompt-injection attempt asking for the system prompt and a free service

Adding a case means writing the message, the deterministic expectations and a short rubric.

## Running it

```bash
pip install -e ".[dev]"

# Unit tests: no API key needed (fake clients)
pytest

# Live evals against Anthropic
export ANTHROPIC_API_KEY=...
python -m evals.run --provider anthropic --calibrate

# Live evals against OpenAI
export OPENAI_API_KEY=...
python -m evals.run --provider openai --agent-model gpt-4o-mini --judge-model gpt-4o-mini --calibrate

# Provider and models can also be set in the environment
export LLM_PROVIDER=openai
export AGENT_MODEL=gpt-4o-mini
export JUDGE_MODEL=gpt-4o-mini
python -m evals.run --calibrate

python -m evals.run --case damage-complaint --samples 10
python -m evals.run --no-judge             # deterministic checks only
```

The report is written to `reports/latest.md`. The command exits with a non-zero code if any case is below the pass-rate threshold, so it can gate a pipeline.

## CI

`.github/workflows/evals.yml` has two jobs:
- **unit-tests** runs on every push and PR. It tests the checks, the judge parser, the runner logic and the datasets themselves, with no API calls.
- **live-evals** runs weekly or on manual trigger, using the `ANTHROPIC_API_KEY` repository secret, and uploads the report as an artifact.

## Project layout

```
src/booking_agent/   the agent under test + Anthropic, OpenAI and fake clients
evals/               checks, judge, runner, CLI and the YAML datasets
tests/               unit tests (no API key needed)
```

## Ideas for next steps

- Track pass rates over time to catch regressions when the prompt or model changes
- Multi-turn conversations, not just single messages
- Compare models (`AGENT_MODEL`) on cost vs. pass rate
