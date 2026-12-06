# 最终综合课程单次流式完整性核验

日期：2026-12-03。

## 问题

对最终 `data/elementary-expanded-v1` 做独立交付完整性核验，防止源库存正确却在合并后丢mandatory内容、混入留出实体/事实、出现错误格式、词表遗漏或超长。仅检查最终路径及manifest明确的8个源和16个eval文件，不递归glob、不检查prototype或被替代版本。

## 根因与处理

本次未发现新的完整性缺陷。没有修改最终候选或任何源数据、模型、训练代码；只增加离线复核器、报告和本日志。没有训练、推理、部署或权重迁移。

复核器 `out/course-expansion-20261203/verify_final_integrity.py` 对1.615GB最终JSONL只做一次stream，逐行同步读取provenance。vocabset、640姓名正则、eval上下文/文档/数学规范事实集合、3004条mandatory消息均在循环外缓存；不为每行重构大集合。借助固定shuffle排序键严格递增检查重复，无需保存180万ID大set。数学只提取实际语法规范键，不重新判分答案/trace或重跑已有120万gold oracle。

## 实际结果

最终 **1,821,734行、128,304,350个user/assistant内容字符**，与manifest完全相符。总耗时119.069秒。内容字符统计不含元数据、persona、role/BOS/EOS或重复训练epoch，不等于这些字符分别代表独立事实。

- 4个输出文件、8个明确源、16个eval源SHA全部一致；persona、参考词表、composer与prompt_contract输入hash另外核对一致。
- 全部消息严格user/assistant交替，CR/LF消息0、开头已知任务标签0、非法split0、词表外字符0。
- 完整persona+roles+BOS/EOS最长1153 token，全部不超过2048；词表6390字符，原4159字符顺序/ID保留，尾部追加2231字符。
- 全1,821,734行的输出ID等于实际完整messages哈希；固定shuffle序严格递增，重复完整内容0。provenance逐行ID、source_index、source_row_id及source_line范围全部对齐。
- 320诗目各4条共1280行、862核心事实各2条共1724行，全部与base-v3规范化后的原始messages逐条逐消息相等，poem_id/core_fact也相同，未截断或替换。
- 640个禁止训练实体在任何user/assistant消息位置命中0；eval上下文交集0，eval文档交集0。
- 实际识别数学语法599,997训练行，与12,000个eval规范事实交集0；整除/余数统一数值对、比较正反问序统一，实际题干提取而非只看scene_id。
- **174,000条base-v3旧math不落入该语法，数值事实隔离仍为UNVERIFIED**。不宣称全部数学从未见过或全局盲测。

## 实际来源分布

| 来源 | 选入行 | 内容字符 |
|---|---:|---:|
| base-v3 | 457,720 | 35,734,704 |
| character | 11,052 | 165,402 |
| curated | 84 | 2,428 |
| rule-math | 599,997 | 31,611,662 |
| rule-reasoning | 600,000 | 39,656,753 |
| science | 5,445 | 376,114 |
| user-state | 147,359 | 20,734,448 |
| writing | 77 | 22,839 |

## 实际能力标签分布

下表由本次stream的subject/能力计数和字符数精确汇总；每个subject恰有一个实测能力标签，不是另读1.6GB所得。非base的7个源也均为单能力，因而可继续精确反推source×capability字符数，详见 `final-independent-distributions.json`。

| 能力标签 | 行 | 内容字符 | 字符占比 |
|---|---:|---:|---:|
| chat | 205,824 | 24,267,038 | 18.914% |
| cot | 60,000 | 4,833,421 | 3.767% |
| essay | 2,016 | 1,146,202 | 0.893% |
| knowledge | 16,770 | 547,301 | 0.427% |
| math | 773,997 | 39,069,437 | 30.451% |
| poetry | 1,280 | 126,220 | 0.098% |
| reading | 10,135 | 5,657,628 | 4.410% |
| reasoning | 680,000 | 45,889,964 | 35.766% |
| tools | 71,712 | 6,767,139 | 5.274% |

math+reasoning合计66.217%内容字符；这些是库存比例，不能当训练抽样、损失权重、回放曝光配方或综合能力均衡证明。总体配方与语义边界由主任务另行记录，当前training_ready仍为false。

## 证据与复现

```powershell
python out/course-expansion-20261203/verify_final_integrity.py
```

复核器拒绝覆盖既有报告，重跑应选择新的报告路径。机器规范键检查可读取封存数据但不向人工输出封存题干/答案，不执行封存模型评测。

| 输出文件 | SHA256 |
|---|---|
| multiple-references.json | `2a650d1d8160748459703f6b6460e943b0af4763735709c78c429dab5b271959` |
| provenance.jsonl | `d93d37a7e8716033243677a68ae7728a54e1e1c6fbc2ad6d9f8e99cba5965e92` |
| train.candidate.jsonl | `dfde0fd3282abc6337efeb2e0df67e5ed84055f5431596c53c315e52ef3e48fe` |
| vocabulary.json | `9a6fb4acb01d3a2582f9bd59065f3ab912cd0b97d664fd76d6f09668d2260a37` |
| manifest.json | `e6e75a1bb73bcac62cbba4d906e121cd30c7d23031abb0790af586c65ca218e9` |

| 独立审查产物 | SHA256 |
|---|---|
| final-independent-integrity.json | `8d0e2c5e09fabfac9465ef0148eb45b79b163761cb4ba1cf23e79335bf1ed590` |
| final-independent-distributions.json | `ab79a5cce6175de458b6e5af36f0cc1203b1f3d66e2aff8d4c41d47570c6bf04` |
| verify_final_integrity.py | `6c1332cf1197b8e45226e14600895a93460c71ff5aa3aa41925c58b3613fa72f` |

## 状态

已解决：最终候选与冻结源/manifest的格式、完整性、mandatory保留、实际新规则语法隔离、全局姓名隔离和编码长度核验。

未验收：广泛语义/年级覆盖、全科曝光配方、模型自然对话/记忆/泛化、严格生成停止、答案位CE、六能力保持，以及新增词表和位置权重迁移。完整性通过不是模型能力通过。
