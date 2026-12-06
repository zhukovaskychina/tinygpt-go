# 独立8K训练

GPU3上的独立实验已完成512步，19:46:11结束，用时约20分41秒，未部署。实际context8192，参数23,071,488（由20M级模型扩展位置表），词表和Transformer层不变。

- 原2K实验受控停在第91步，权重和曝光账本保留。
- 初始化SHA：`ed807ffb7b7718860abc071544f16419823d198bdef2646793cbebc2611aa6ce`，旧短输入logits保持一致。
- 原545,008行全部保留；新增1536行长阅读、长记忆、长工具注册表训练，另有构造开发/留出。
- 512次更新，macro batch1074；设备microbatch上限64，并限制行数×最长长度平方不超过268435456；FP32。
- 实际累计曝光ledger逐字节检查通过：546,544行全部覆盖，两阶段合计每行最多见2次。
- 正式入口：`scripts/run_context8k.py --train`；冻结73项输入，不覆盖旧目录或已发布权重。
- GPU3根目录：`/root/autodl-tmp/elementary-context8k-20261204-v1`。
- 训练进程已结束；日志`reports/student-training-v1.log`，输出`student-training-v1/`；每10步日志、每128步保存。
- 只读查询：本地`python -B out/elementary-context8k-20261204-v1/source/check_training.py`。

该目录复用前一冻结包的原始训练文件，manifest显式记录相对路径和SHA；原数据在GPU3本机，不能删除旧数据目录。长数据可由`scripts/build_long_context_course.py`生成到新目录，拒绝覆盖已有输出。模型权重和大型语料不作为代码推送。

最终权重已下载至本目录`candidate/mixed-2026-12-04-194549-comprehensive-balanced-course.json`，SHA256 `8bce84f3412a506b51200398738338845fac1e61c6e0c3c0788eedec37a32de6`，原训练meta随附。评测报告`content-review-v1/report.json`。

六能力每项100题实际内容复核：数学5、推理46、聊天84、作文0、真实工具0、CoT19。相对本轮初始化无超过5点回归，但绝对能力未达标；聊天为窄人设/拒答集合，不代表通用自然聊天。长阅读字段匹配3/64、提供历史记忆1/64、长工具首调用0/8，不能交付为具备8K理解能力的模型。原始输出保留，不把旧长度/模板代理分当语义分。

完整记录：`docs/logs/2026-12-04-context8k-training.md`。
