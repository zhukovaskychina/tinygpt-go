# Units Contract 20M Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans task-by-task.

**Goal:** 修正并冻结单位数据合同，完成一次19.5M热启动训练及能力核验。
**Architecture:** 新生成器、独立合同审计、新训练执行器复用既有GPT数学；所有新实验独立目录。
**Tech Stack:** Python stdlib + GPU PyTorch；Go兼容checkpoint。
**Spec:** docs/superpowers/specs/2026-12-03-units-contract-20m-design.md

## Global Constraints

- 不覆盖已有数据/权重/报告；保持deployment=false；禁止运行时求解器。
- 单行本轮最多2次，总唯一内容token>=40M；六能力回放40%，每类存在。
- 基线与候选同面板、同提示、完整原文；任一旧能力回归>5点停止定位。
- 本任务不提交、不推送、不部署。

## Review Focus

- 模式与方向意外绑定、同问题冲突答案。
- 留出基数/组合泄漏与封存输出被打开。
- 全batch归一化、padding、shift与CE掩码错位。
- 回放稀缺类别过度重复或训练/评测重叠。
- 长输出截断、停止元数据和原文丢失。

## Tasks

- [x] 1. 新生成器scripts/build_units_contract.py及test_build_units_contract.py：先失败测试，验证数学、方向/模式、隔离、拒绝覆盖，再生成冻结数据和合同审计。训练使用修正v2，v1未训练。
- [x] 2. 新训练器scripts/train_units_contract.py及test_train_units_contract.py：固定来源配额、无放回最大曝光2次、全batch归一化、旧执行等价、进度/元数据；先测后实现。
- [x] 3. 新回放构建scripts/build_units_contract_replay.py及test：从现有原始六能力数据去重/OOV/context过滤，保留带标签、冻结与评测零重叠。
- [x] 4. 整合审计并运行相关Python、go build/vet/test；冻结运行预算、打包xz上传GPU，执行数值等价及基线评测。
- [x] 5. 首轮训练完成，回归后按AGENTS定位并做一次固定抽样的回放损失均衡修正；两轮均未验收。最后候选和meta已下载、SHA校验、Go两例逐字对齐。完整日志/输出保留，停止试训，无部署。

Ledger: out/units-contract-20m-20261203/progress.md，恢复时先读；记录任务归属及运行PID，不重启已完成任务。
