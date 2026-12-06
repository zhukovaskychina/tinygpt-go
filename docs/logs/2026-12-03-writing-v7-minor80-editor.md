# writing-v7 原80篇 minor 的局部编辑候选

- 日期：2026-12-03；本次编辑与核验完成时间 2026-12-03T23:31:19+08:00。
- 问题：完整200篇已独立审为100 accept / 80 minor_edit / 20 reject。需要有据编辑原80篇，不能把改后文本追认成原教师已正确，也不能重写20 reject凑数。
- 根因：已读80篇实际全文和逐条审稿意见，问题包括角色称呼、物品位置、动作主语、计数/时序、语言搭配、未核阅读材料归属、非正文标题/提示混入。不是所有文学比喻、感受、拟人或同一句有目的复读都有事实错误。166号对真实童话的具体依赖超出本次原创材料轻修边界。
- 处理：新增 `scripts/edit_writing_v7_minor80.py`、`scripts/test_edit_writing_v7_minor80.py`，只写新目录 `data/balanced-writing-v1/body-batch-v7/minor80-editor-v1/`。没有GPU、教师调用、学生训练、模型修改、部署或提交。
- 状态：局部编辑候选已完成；独立复审尚未完成，正式可用量未据编辑自动增加。所有候选 `training_ready=false`、`body_review_pass=false`、`deployment=false`。

## 输入冻结及核对

| 输入 | SHA256 |
| --- | --- |
| `out/balanced-course-training-20261203/writing-v7-200-parsed-v1/bodies.candidate.jsonl` | `59939e44b60066158391323f6ed42deae7c758e3e9287765f29dfbeda00b4aad` |
| `out/balanced-course-training-20261203/writing-v7-200-review-inputs-v1/combined-full200-review-v1/reviews.jsonl` | `eb46ed24031511f0c8f4f6ed78bfdaddb1f83bebb6e05d239ac9de5f0a90e459` |
| `data/balanced-writing-v1/body-batch-v7/frozen-plain-t0-v2-reading/jobs.body.jsonl` | `f28fc93f5b566a6a7307a7b7d0d5dbd5f35c41e28cb79f60f7ae05bda00dd66b` |
| `data/balanced-writing-v1/scope-v2/contract.json` | `9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd` |

200条均核对 document_id、实际正文SHA、原完整job canonical SHA、job metadata 与正文 source_metadata 一致；policy SHA一致。结束时重新计算以上四个文件哈希，均未变化。原合并决策100/80/20不改。

## 编辑范围与实际数量

- 原80 minor中，79条形成编辑候选；166号1条 deferred。原20 reject只输出隔离索引，没有正文编辑。原100 accept只输出未改索引。
- 79条依次保留 parent_document_id / original_work_id、源行与canonical行SHA、完整原source row、原教师输出/任务SHA、原source card ID/SHA、完整原审稿、当前policy。编辑版本不增加独立作品数。
- 131个显式操作，其中134个实际正文替换发生位置；标题操作另计。78篇正文变化，142号仅更正题名。79篇原正文共32599字符，改后32569字符，最长607字符，未截断长文。
- 年级仍为原卡：四年级28、五年级24、六年级27。体裁：记叙62、写人3、写景5、状物9。没有改成年级更低的短片段来补配额，没有新增文书日期。
- 真标题头精确删除14条：5/48/52/82/95/110/154/182/183/191/192/193/199/200。每条只删起首第一个与真正 title 逐字一致的独立标题；194/195/196等把题名自然作为首句主语的正文未被删除。
- 156/162的起首“一个故事”按原审稿指出的非正文标头，单独登记为显式非正文前缀删除，不冒称与真实title一致。176精确删去复制进正文的原卡写作指令整段，原始内容仍保留。
- 129题名改为《背起空书包的时候》，142改为《笑着讲完的故事》。原title、原卡metadata不改，候选current title、title前后SHA与完整diff另列；下一独立审稿必须能看到这一差异。
- 166保留《格林童话》《白雪公主》的具体人物/结局。常见剧情不等于已证明伪造，但直接换名说原创会改变来源情境，故deferred，不作忠实轻修，不补写原创版本。

各次变更都记录准确before/after、normalized字符坐标、对应原raw坐标及实际raw before/after、操作前后正文/raw SHA。替换时只修改选中的字面范围，其他raw字符（含段落）不动。每篇另存完整raw unified diff、完整单段正文diff及题名diff。源教师raw未改；当前 `body_raw` 明标为编辑稿，不再沿用顶层教师输出SHA冒充新教师产物。

## 全文编辑回读

编辑者对79篇改后全文和全部后文做了连续性回读；这是编辑者检查，不是第二个独立审稿人，也没有给改后11项rubric打全真。

本次修正保留原人物、事件主旨和情感表达。例如：外婆发给儿子的语音称谓；预算内另一本素描本；父亲松扶车手而孩子握车把；湿盆依老师原有说明分别处理；熟豆旧组结束、另取生豆新组观察；猫重新回箱后才摸到箱内背部；午休结束再交流。原始错误和原格式fail仍在账本中。

回读还补清41号家中夜晚写稿至第二天到校与同桌对话的转换、135新旧豆组时间转换、148午休前开场。157号删除未经支持的北极熊单因素防滑解释，并把该问题明确保留待查；同时删掉企鹅进化只归因寒冷环境的过度概括，没有为未知科学细节临时编新答案。36/41/59/153/170把合成阅读材料边界明确为原创，不假托真实名著章节。191只提真实书名与一般海底主题而无伪造具体原文，未机械删书名。

本次仅79条编辑候选，不是79条独立复审通过；也不代表教师原生成率或学生模型能力得到提升。

## 输出与复现

输出均在 `data/balanced-writing-v1/body-batch-v7/minor80-editor-v1/`：

| 文件 | SHA256 |
| --- | --- |
| `bodies.candidate.jsonl` | `5e859f0019b80b0ce353f4925c904cef48f011f982de34d7ae18422d4c0a3897` |
| `edits.actual.jsonl` | `7e2921446418f0e97b3a8e63945ff7b80db2afb09c0202886e5c5cfd1dba0b5a` |
| `deferred.jsonl` | `df2c2079ae48bce141754edd6f7fd604fb6a79b128b87e52fce75fb7597bd339` |
| `reject20.isolation-index.jsonl` | `6740087243ebdf7f46ba904ea1eec6cd62a6410edf04073e830f760d4953dddb` |
| `accept100.unchanged-index.jsonl` | `c58ab333e17bd63a3cd1b514ea14efa20cc97079248dfd0f13eb16458bc18b07` |
| `manifest.json` | `7ce34eda22d104f34168b3236373eca922c9a070cac92d2440bbd563d6de039d` |

```powershell
python -m unittest discover -s scripts -p test_edit_writing_v7_minor80.py -v
python scripts/edit_writing_v7_minor80.py --out <新的不存在的目录>
```

6项回归测试通过：源漂移阻止生成、拒覆盖、逐条/逐操作反向坐标回放恢复全文、未改raw字符保留、合法正文题名不误删、年级/体裁/parent及待审状态保留。最终额外核对79份候选与79份ledger的receipt hash全部匹配、manifest中全部文件SHA匹配、唯一parent79、单段正文六类禁标签零、CR/LF零、raw经既有空白归一化逐字等于当前body。

没有修改Go训练/推理路径，未以Python编辑测试冒称Go验收或内容独立通过。下一步是另一代理或root对实际79篇编辑后全文独立审稿并绑定新body/title SHA；未通过者继续隔离。冻结源、原审稿和历史失败不回写。
