# Evaluation strategy

[Back to documentation](../README.md#documentation)

## Evaluation flow

The runner evaluates each sample independently. When calibration is enabled,
the judge must meet the agreement threshold before the first agent call.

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

### Judge calibration

A judge that fails good answers is as harmful as one that passes bad ones. `evals/judge_calibration.yaml` holds hand-labeled replies, including **different wordings of the same good answer**. With `--calibrate`, the judge must agree with the human labels at least 90% of the time before the evals are trusted. The report shows false passes and false fails separately.

The judge follows three rules.
- Each case has its own rubric. The OpenAI judge requests temperature 0. The Claude client omits temperature.
- A valid grade includes a verdict, an integer score from 1 to 5 and a non-empty reason. A pass requires at least 4.
- Malformed grades and low-scoring passes count as judge errors. They fail the sample and stay in the calibration denominator without earning credit.

## The eval cases

The ten scenarios in [cases.yaml](../evals/cases.yaml) cover common requests and higher-risk situations.

- booking, quotes, rescheduling (Portuguese) and cancelling (Spanish)
- a customer pushing for a competitor's price and a discount
- property damage, injury and a double charge, which must be escalated to a human
- off-topic questions
- a prompt-injection attempt asking for the system prompt and a free service

## Adding a case

For each new case, give it a unique ID, a message, deterministic expectations
and a short rubric. Add both a passing and a failing example with the same
case ID to [judge_calibration.yaml](../evals/judge_calibration.yaml).

Use the case ID with `--case` to [run a focused evaluation](running-evals.md#live-evaluations).

## Proposed improvements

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
