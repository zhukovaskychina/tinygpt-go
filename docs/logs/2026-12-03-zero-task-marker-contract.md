# 六任务标记实际输入清零

- 日期：2026-12-03（Asia/Shanghai）。
- 问题：用户明确禁止把六种人工题型标记喂给模型；要求核验实际训练/回放/评测和最终编码，而非仅删除常量。
- 根因：旧normalizer只剥离user前缀，编码入口只检查user前缀；即使已整理源本来无标记，也无法阻止assistant、内部引用或persona将来漏入。
- 处理：保留历史`normalize_messages`语义供历史重现；新`normalize_training_messages`清理六标记在全部消息位置，`assert_no_task_markers`全位置断言。新packer和评测strip模式采用严格合同，训练入口在任何tokenizer lookup前拒绝所有位置及persona标记。分类元数据不编码；机器JSON工具协议、问答边界、newline/EOS不删除。旧冻结文件不改。

## 当前源全量检查

复现：

```powershell
python scripts/audit_course_task_markers.py --data data/elementary-comprehensive-v3/train.jsonl --data data/poetry-balanced-course-v1/train.jsonl --data data/planning-tools-course-v1/verified-v1/train.jsonl --data data/pinyin-balanced-candidate-v1/train.candidate.jsonl --out <新输出目录>
```

实际输出 `out/balanced-course-training-20261203/task-marker-audit-v1/report.json` 记录每文件SHA、原始及规范化user/assistant逐标记计数：

| 文件 | 行数 | 原始模型文本六标记合计 | 规范化后 |
|---|---:|---:|---:|
| elementary-comprehensive-v3/train | 457720 | 0 | 0 |
| poetry-balanced-course-v1/train | 14064 | 0 | 0 |
| planning-tools-course-v1/verified-v1/train | 36000 | 0 | 0 |
| pinyin-balanced-candidate-v1/train.candidate | 5006 | 0 | 0 |

因此这些源不是本次才剥掉标签；它们原本已无这六标记。新增防线用于防止后续补作文/回放/工具等再次漏入。`TASK_LABELS`在当前脚本的定义/使用点只用于剥离、拒绝和测试，没有拼入当前综合提示。历史入口及显式keep重现不作为正式新合同。

四源合计512790行；1280条全文背诵与旧v3重复，正式整合不能两次选入。20个同问题多目标候选中本次去标签引起的候选为0，其他20仍需语义核对，不能只凭同问题就判错误。原始冲突索引与重复路径保存在同目录。

## 评测与最终编码

新建 `out/balanced-course-training-20261203/eval-contract-v2`，六能力各100题、全部assistant历史与user使用同一严格无标签口径，SHA在manifest；v1冻结不覆盖。当前六文件实际输入标记0。

新训练器对六标记×四消息位置、persona/prefix均在查词前拒绝；独立回归验证真正编码IDs解码无标记，分类元数据允许保留。远端 `trainer-numerical-tests-v4.log` 的训练/迁移16项全部通过。normalizer5、评测11、packer2项检查通过。最终正式课程尚未生成，必须在其实际文本/编码上再全量查并重算长度、曝光、去重及split泄漏，不以本次库存扫描替代。

## 状态

部分解决：严格入口与当前所列源/评测零标记已验证；后续新作文、边界工具及最终课程全量检查仍待完成。学生未开训，不部署。全局语义泄漏和内容正确性不由零标签计数证明。
