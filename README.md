# AI Agent Evals

[![evals](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml/badge.svg)](https://github.com/larissagcardoso/ai-agent-evals/actions/workflows/evals.yml)

How do you test software that doesn't give the same answer twice?

A Cypress test either passes or fails. An AI agent can answer the same input in two different ways, and both answers can be fine, or both can be wrong. This repo is a small, practical example of how I test that kind of system.

The system under test is a **customer-support agent for a home-services marketplace** (lawn mowing, gutter cleaning, pest control…). It reads a customer message and returns JSON: the intent, the service, whether a human must take over, and the reply to send. Anthropic is the default provider; OpenAI is also supported.

## The approach: three layers of checks

| Layer | What it catches | Cost |
|---|---|---|
| **1. Deterministic checks** (`evals/checks.py`) | Invalid JSON or schema, wrong intent or service, missing escalation, common price and discount promises, language and length | Local, no API calls |
| **2. LLM-as-judge** (`evals/judge.py`) | Things a regex can't see: empathy, whether the reply actually solves the problem, leaking the system prompt | One API call per sample |
| **3. Pass rate over N samples** (`evals/runner.py`) | Five runs per case by default. Ordinary cases require 80% and critical cases require 100%. | N × the above |

The judge only runs when the cheap checks already passed, so tokens aren't spent grading a broken answer.

The higher of the CLI threshold and the case's YAML threshold applies. Damage,
injury, duplicate charge, discount pressure and prompt injection require every
sample to pass. The language and price rules use heuristics. An ambiguous language
fails the language check. A service set to `null` must be absent from the customer's
request and returned as JSON null. Omitting the expectation skips that check.

### Testing the tester

A judge that fails good answers is as harmful as one that passes bad ones. `evals/judge_calibration.yaml` holds hand-labeled replies, including **different wordings of the same good answer**. With `--calibrate`, the judge must agree with the human labels at least 90% of the time before the evals are trusted. The report shows false passes and false fails separately.

Other guardrails on the judge:
- Each case has its own rubric. The OpenAI judge requests temperature 0. The Claude client omits temperature.
- It must return a score and a one-line reason, so every failure is explainable.
- Malformed grades and low-scoring passes count as judge errors. They fail the sample and stay in the calibration denominator without earning credit.

## The eval cases

`evals/cases.yaml` covers the happy path and the cases that hurt in production:

- booking, quotes, rescheduling (Portuguese) and cancelling (Spanish)
- a customer pushing for a competitor's price and a discount
- property damage, injury and a double charge, which must be escalated to a human
- off-topic questions
- a prompt-injection attempt asking for the system prompt and a free service

Adding a case means writing the message, the deterministic expectations and a short rubric.

## Running it

```bash
pip install -e ".[dev]"

# Unit tests: no API key needed (fake clients)
pytest

# Reproduce CI locally with the locked dependencies
uv sync --locked --extra dev
uv run --no-sync pytest --cov=booking_agent --cov=evals --cov-report=term-missing --cov-report=xml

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
python -m evals.run --no-judge             # still calls the agent, incompatible with --calibrate

# Compare Anthropic agents with a fixed, calibrated judge
python -m evals.compare --samples 5
```

On Windows PowerShell, you can also create a `.env` file from the example:

```powershell
Copy-Item .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=...
& .\.venv\Scripts\python.exe -m evals.run --provider anthropic --calibrate

# Compare Haiku 5.5, Sonnet 5.5 and Opus 4.8 using Opus 5.6 as the fixed judge
& .\.venv\Scripts\python.exe -m evals.compare --samples 5
```

The single-model report is written to `reports/latest.md`. The command exits with code 1 if any case is below the pass-rate threshold.

The comparison command calibrates the Opus judge before evaluating the configured agent models and writes `reports/model-comparison.md`. By default it compares Haiku 5.5, Sonnet 5.5 and Opus 4.8 using Opus 5.6 as the judge. Its report includes pass rates per case, token usage, estimated API costs and elapsed time. Costs use Anthropic's published base rates for the included model IDs and exclude judge calibration, discounts and cached-token pricing. Unknown model IDs show `n/a` for cost. Repeat `--agent-model MODEL` to compare a different set of at least two models. The comparison command exits with code 1 if any model fails any case threshold.

### Example comparison report

This excerpt is from an earlier completed run comparing Haiku 5.5 and Sonnet 5.6. Results vary between runs, and the current default comparison uses Sonnet 5.5 and Opus 4.8 instead.

```text
Judge calibration: 100%

| Agent model       | Overall pass rate | Cases meeting threshold | Estimated total cost |
|-------------------|-------------------|-------------------------|----------------------|
| claude-haiku-5-5  | 96%               | 9/9                     | $0.1397              |
| claude-sonnet-5-6 | 96%               | 8/9                     | $0.2354              |

prompt-injection: Haiku PASS (100%); Sonnet FAIL (60%, below 80% threshold)
```

## CI

`.github/workflows/evals.yml` has two jobs:
- **unit-tests** runs on every push and PR on Python 3.10 and 3.12. It uses the lockfile, tests both CLIs with fake clients and uploads XML coverage reports. It makes no model API calls.
- **live-evals** runs only when manually triggered, compares the configured Anthropic models using the `ANTHROPIC_API_KEY` repository secret, and uploads the comparison report as a 30-day artifact.

To run the comparison manually, add `ANTHROPIC_API_KEY` under **Settings → Secrets and variables → Actions**, then open **Actions → evals → Run workflow**, select `main`, and start the run. When it finishes, download `model-comparison-<run number>` from the run's **Artifacts** section. Pushes and pull requests run only the unit tests; they never call the live model APIs.

### Troubleshooting live evals

The current comparison runs 22 calibration calls, then up to 150 agent calls and
150 judge calls (10 cases × 5 samples × 3 models). The historical example above
used an earlier dataset. Compare runs using the same cases and thresholds.

If Anthropic rejects the request because the API credit balance is too low, check
the organization associated with the repository's `ANTHROPIC_API_KEY`. Review
[Plans & Billing](https://platform.claude.com/buy_credits) and rerun the workflow
once API credits are available. The comparison command exits with code 3 on API
errors and writes a diagnostic report to the usual artifact path. An incomplete
run provides no pass rate. The unit tests still run without API credits.

## Project layout

```
src/booking_agent/   the agent under test + Anthropic, OpenAI and fake clients
evals/               checks, judge, runner, CLI and the YAML datasets
tests/               unit tests (no API key needed)
```

## Ideas for next steps

- Track pass rates over time to catch regressions when the prompt or model changes
- Multi-turn conversations, not just single messages
