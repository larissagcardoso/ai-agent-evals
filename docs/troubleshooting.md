# Troubleshooting

[Back to documentation](../README.md#documentation)

## A case failed despite a high overall score

Open the failed samples in the [report](running-evals.md#reports-and-exit-codes).
Check the case threshold and failure reason. For example, a single missed
handoff fails a critical case even if every other sample passed.
Use `--case` with the affected ID to investigate it separately.

## Calibration stopped the run

An agreement score below 90% stops the evaluation before agent sampling.
Check the false passes, false fails and judge errors. Review the
[rubric](../evals/cases.yaml) and [labeled replies](../evals/judge_calibration.yaml)
for the same case. Invalid arguments can also produce exit code 2, so read
the CLI output if no calibration report exists.

## The live job was skipped or has no report

Pushes and pull requests only run offline tests. For a live comparison,
[trigger the workflow manually](running-evals.md#github-actions).
If it stops before calling the API, verify that the repository secret
`ANTHROPIC_API_KEY` is set. The upload step requires a report file.

## Anthropic rejected the request

If Anthropic rejects the request because the API credit balance is too low, check
the organization associated with the repository's `ANTHROPIC_API_KEY`. Review
[Plans & Billing](https://platform.claude.com/buy_credits) and rerun the workflow
once API credits are available. The comparison command exits with code 3 on API
errors and writes a diagnostic report to the usual artifact path. An incomplete
run provides no pass rate. The unit tests still run without API credits.
