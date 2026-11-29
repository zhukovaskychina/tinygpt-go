# Task D diagnostic runner fix

`scripts/train-reasoning-diagnostics.ps1` now applies the training-accuracy and minimum dev-class-recall thresholds to the selected checkpoint. Dev correct count, minimum-class recall on a tie and earliest update on an exact tie still determine selection. Foundation stopping is eligible after 1,000 completed updates. The configured stopping rule now names the selected checkpoint explicitly.

The runner writes a `running` summary with zero completed steps and zero snapshots before the first chunk. It records `failed`, the exception message and the last fully evaluated step when a chunk fails, along with any previously selected checkpoint and evaluated snapshots. It propagates the error after writing the summary and restores the working directory.

## Verification

The following command ran from the project root with PowerShell 7.6.9 on Windows.

```powershell
pwsh -NoProfile -File .superpowers/sdd/reasoning-expansion/task-d-runner-test.ps1
```

The five public runner fixtures first ran against the original script and returned exit code 1. Four checks detected the expected defects. The earlier 94/96 checkpoint with 30/32 minimum recall was exported under `foundation_gate` after a competing 93/96 checkpoint reached 31/32 in every class. The pre-chunk summary was absent, the first failure left no summary and a later failure left `running`. The qualified-selection control passed on the original script.

The corrected script and final test returned exit code 0.

```text
PASS gate requires minimum budget and qualified selected training and dev scores
PASS current model cannot qualify a different selected checkpoint
PASS selected model can satisfy the gate after minimum completed updates
PASS first chunk sees initial running summary
PASS first failed chunk writes a failed summary and propagates failure
PASS later evaluation failure preserves prior selection and propagates failure
```

The gate check loaded only the function AST to exercise the 999/1,000-step boundary and the 95/96 selected training score just below 99%. Public runner fixtures invoked the real script and its scoring pipeline with a temporary stand-in that emitted synthetic reports or returned exit failures 41 and 42. They kept all reports and checkpoint placeholders in a dedicated temporary directory. `[System.Management.Automation.Language.Parser]::ParseFile(...)` returned zero errors for both scripts and the production script's first three bytes remained `EF-BB-BF`.

Frozen data, real model artifacts and the live server were outside these fixtures. The checks establish the experiment runner behavior. Real model accuracy is measured by the scheduled training and evaluation.
