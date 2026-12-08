# F 复用 E 的零步实测

日期为 2026-12-02。状态为已通过本地协议和逐文件复制测试，未启动 GPU。

E 和 F 共享同一 C 权重，在 0 步进行完全相同的推理。两个实验各跑桥接 fit、dev 合计已有 47800 条，另有字符、旧绑定和六能力。既有控制器把每个结果绑定运行级输入哈希；即使只改变训练损失也会产生新的运行标识，需要重新核验推理部分的等价性。

F 引擎 `out/bridge-trainer-20261202-v2/bridge-stage-engine.tar.xz` 的 SHA256 为 `7064d902e31e4fca2f9f3c60f76545aa24e0225f7d3547bbb124b809afd173f7`。数据与评分继续使用 v1 的 bridge-lock.json。原 v1 的 packet SHA 为 `5b5d3138a6be1dea1008aa4d05c65b24963b06000e45f163d8ea0629f8b03ae1`。

`bridge_step0.py` 只读取来源运行的 evaluations/step-0，要求已写完报告和五个面板。指纹覆盖源 inputs 身份、原始报告、完成记录、全部原始数据、摘要及各面板自己的真实输入。导入前检查权重、课程合同、六能力用例、Python、torch、设备、batch、解码 token、脚本、模型工具、persona 和逐面板文件哈希。新目录获得独立原始字节副本和 origin.json；控制器重算目标模型的报告、门槛和学习曲线，用新的运行 SHA 建立 identity。中间和终态评分从各自实际快照执行。

F 指 v2 引擎目录，E_OUT 指有完整 step-0 报告的普通 CE 对照运行，O_F 指全新训练目录。两臂的 eval-batch 和 gate 策略应使用预登记值。默认 batch 为 16。

```bash
H0=$(/root/miniconda3/bin/python "$F/bridge_step0.py" "$E_OUT")
nohup bash "$F/run_bridge_gpu.sh" launch "$C" "$H" "$B" "$B/eval_entity_bridge.py" "$E/bridge-lock.json" "$L" "$O_F" --qk .5 --value .25 --gate-action report --reuse-step0 "$E_OUT" --reuse-step0-sha "$H0" > "$O_F.controller.log" 2>&1 &
```

CPU 测试使用三个既有评测器的真实输入格式，覆盖合法导入、独立复制、变更权重、变更评测 batch、变更课程、错用旧样本注册表和原始结果被改动。源被更改后，目标的已复制逐题结果仍保持原始字节。复现命令为 `python -m unittest discover -s scripts -p test_bridge_step0.py`，需装有 CPU torch。
