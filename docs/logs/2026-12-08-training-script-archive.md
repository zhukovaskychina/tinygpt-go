# 2026-12-08 训练脚本梳理与旧 Go 训练器归档

## 日期

2026-12-08

## 问题

`scripts/` 下约 1,129 个脚本，其中训练相关约 116 个，跨越多个实验时期。当前训练入口与历史实验脚本混在一起，难以判断哪些还能用、哪些已被取代。要求：梳理全部训练脚本，去掉过期脚本。

## 判定口径

用户确认两点：

- **过期范围** = 2026-11-29/30 的旧 Go 训练器脚本（`train-*.ps1` + `continue-*.ps1`），共 47 个。这批属于 reasoning-v2/v3/v4、size、information、numeric、persona、unified-resume 的纯 Go 训练实验，已被 12 月的 GPU / 统一模型管线取代。
- **处理方式** = 归档到 `scripts/_archive/`，不硬删除，保留 git 历史与可复现性。

本次保留的当前管线：

- 统一模型综合课程：`scripts/train_comprehensive_course.py`、`scripts/train_units_contract.py`
- 探针 / 评测入口：`run_core_optimization.py`、`run_core_learning_rate_probe.py`、`run_teacher_backend_diagnostic.py`
- GPU 谱系：`p0-pilot-*.sh`（v1–v9）、`dpo-v10/v11-*.sh`、`stage{E,G,HI,L,M,PL}-*.sh`
- 12-01 的 `train-l0-*.sh`、`train_pointer_v4.py`、`train_crf_v4.py`，以及 12-01/02 的绑定/多跳/图谱单任务脚本本次不在范围，保留待后续确认。

## 处理

1. `git mv` 47 个脚本到 `scripts/_archive/2026-11-29-go-trainer/`。
2. 归档脚本的仓库根定位由 `Split-Path -Parent $PSScriptRoot` 改为向上三级；文件深了一层，不改会定位到 `scripts/_archive/` 而不是仓库根。
3. 同步活跃引用与钉住的内容哈希：
   - `README.md`：两条复现命令改指归档路径。
   - `scripts/audit_training_sampling.go`：runner 路径 + 钉住哈希。
   - `scripts/recover-size-pair-fields-micro.ps1`：路径 + 钉住哈希。
   - `scripts/build_unified_baselines.py`：文档中的路径。
   - `scripts/test-fixed-stage-interval.ps1`、`scripts/test-semantic-gate.ps1`：默认 runner 路径。
   - `internal/training/slot_probe_test.go`：路径 + 钉住哈希（`TINYGPT_SLOT_PROBE` 默认 SKIP）。
4. 历史文档（`docs/*.md`、`docs/logs/*`、`.superpowers/sdd/*`）中指向旧路径的链接保留不动，作为历史记录，未逐条改写。

## 证据

- 归档后 `scripts/train-*.ps1`、`scripts/continue-*.ps1` 归零；`scripts/_archive/2026-11-29-go-trainer/` 共 47 个文件。
- 代码级残留引用扫描（排除 `docs/`、`.superpowers/`、`_archive/`）：0 处。
- `go build ./...` 通过；`go vet ./...` 通过；`go test ./...` 全部通过。
- `powershell test-fixed-stage-interval.ps1`：2/2 PASS；`test-semantic-gate.ps1`：8/8 PASS。
- 并发观察：操作期间另一进程提交 `3d18562`，已包含本次归档重命名；后续根路径与哈希同步为工作区未提交改动。

## 状态

已解决（本次范围内），归档与同步改动随本记录一并提交。下一次可评估是否归档 12-01/02 的旧单任务推理脚本（约 90 个），需另行确认。

本次为脚本整理，不是训练运行，无模型参数更新，未产生新检查点。
