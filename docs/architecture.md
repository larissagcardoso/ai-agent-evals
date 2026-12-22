# Architecture

[Back to documentation](../README.md#documentation)

See the [system diagram](../README.md#system-architecture) for the component boundaries.

## Agent and evaluator

The agent and judge share the [client interface](../src/booking_agent/llm.py)
but use separate prompts. The runner passes the parsed response to the
deterministic checks and sends the customer message, reply and case rubric
to the judge when eligible. The agent never receives the rubric or expected
answers.

The agent handles one customer message per call. The evaluation runner repeats
that call and grades each sample. Both use the same Python client interface,
which also accepts a [FakeClient](../tests/doubles/fake_client.py) for offline tests.
Tests inject this client to control replies and inspect calls without contacting a provider.
The installed package exposes only the real clients.

## Entry points

- [evals.run](../evals/run.py) evaluates one agent using Anthropic or OpenAI.
- [evals.compare](../evals/compare.py) evaluates multiple Anthropic agents with the same calibrated judge.
- [runner.py](../evals/runner.py) coordinates sampling, grading and Markdown reporting for both commands.

See the [evaluation flow](evaluation-strategy.md#evaluation-flow) for the order of checks.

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
