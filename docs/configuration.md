# Configuration

[Back to documentation](../README.md#documentation)

## Providers and credentials

Live evaluations use paid model APIs. Set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`
in your environment or in a local `.env` based on [.env.example](../.env.example).
Keep credentials out of Git. On PowerShell, create the file only if it is missing.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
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

## Where to make changes

| Change | File | Responsibility |
|---|---|---|
| Pricing, cancellation, escalation, scope, language or tone | [business_rules.yaml](../src/booking_agent/rules/business_rules.yaml) | Agent policies and maximum reply length |
| Supported classifications | [intents.yaml](../src/booking_agent/rules/intents.yaml) and [services.yaml](../src/booking_agent/rules/services.yaml) | Unique identifiers such as `lawn_mowing`. The loader adds the null service option. |
| Agent instructions and response format | [system_prompt.md](../src/booking_agent/prompts/system_prompt.md) | Template populated by [prompt_loader.py](../src/booking_agent/prompt_loader.py) |
| Parsing a model response | [schemas.py](../src/booking_agent/schemas.py) | Preserve raw text, parsed data and JSON errors for diagnosis |
| Acceptance criteria | [checks.py](../evals/checks.py) and [cases.yaml](../evals/cases.yaml) | Independent QA contract, per-case expectations, thresholds and rubrics |
| Judge instructions and inputs | [judge_prompt.md](../evals/prompts/judge_prompt.md) and [judge_input.md](../evals/prompts/judge_input.md) | Scoring instructions and the message, reply and rubric sent for review |

The loader validates the YAML and fills the Markdown template at import time.
Restart the process after editing these files. Customer messages go to the model
separately from the system prompt. In templates, use `$$` for a literal dollar sign.
Ordinary dollar signs in YAML policies or customer messages need no escaping.

For example, changing `max_words` from 80 to 150 updates the instructions the
agent receives. QA still rejects an 81-word reply. A consistency test flags
the disagreement until the new limit is reviewed. To change a policy, edit
the relevant YAML entry, add a regression case and run `pytest` before using
paid models.

See [Running evaluations](running-evals.md) for commands and [Adding a case](evaluation-strategy.md#adding-a-case) for test data requirements.
