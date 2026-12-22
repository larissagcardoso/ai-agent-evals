# Running evaluations

[Back to documentation](../README.md#documentation)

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

## Live evaluations

[Configure a provider and API key](configuration.md#providers-and-credentials)
before using these paid commands. The `--no-judge` option still calls the agent.
It cannot be combined with `--calibrate`.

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

See the [example results](../README.md#example-results) or [diagnose a failed run](troubleshooting.md).

## GitHub Actions

The [GitHub Actions workflow](../.github/workflows/evals.yml) defines two jobs.
- **unit-tests** runs on every push and PR on Python 3.10 and 3.12. It uses the lockfile, tests both CLIs with fake clients and uploads XML coverage reports. It makes no model API calls.
- **live-evals** runs only when manually triggered, compares the configured Anthropic models using the `ANTHROPIC_API_KEY` repository secret, and uploads the comparison report as a 30-day artifact.

To run the comparison manually, add `ANTHROPIC_API_KEY` under **Settings → Secrets and variables → Actions**, then open **Actions → evals → Run workflow**, select `main`, and start the run. When it finishes, download `model-comparison-<run number>` from the run's **Artifacts** section. Pushes and pull requests run only the unit tests; they never call the live model APIs.
