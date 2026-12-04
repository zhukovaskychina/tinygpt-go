# v9 后50中25篇局部改稿独立全文复核

- 日期：2026-12-04，Asia/Shanghai。
- 问题：root 的25篇编辑不能由作者自批；须读完整原文、新文、源卡与job，验证编辑操作后重新审查所有段落。
- 根因：多数原缺陷已有局部处理，但仅检查ops无法发现全文残留的感官表达、搭配和源卡缺项。审稿同时需要避免把文学比喻、舞台扮演和常规动作省略升级成硬事实错。
- 处理：本代理为 AI 独立审稿者，并非这些25篇的编辑作者或人类专家。逐篇读原/新全文与源卡，读完整共用system及各grade/genre的完整prompt，程序验证其余同组prompt严格相同。未用 root 初稿判定代替阅读。未改候选、原raw或冻结源。

## 阶段一：25篇首版独审

输入：`data/balanced-writing-v1/body-batch-v9/last50-root-editor-v1/edits.actual25.candidate.jsonl`

SHA256：`355ca22d51738f98038bbf4f43763dfaa99114db96fca22dfea2a895740b8847`。

独审结果：**23 accept、2 minor_revision、0 reject**。这是改稿语义结果，不追认为原教师输出通过；67项原文替换已逐次验证before/after SHA与出现次数，并精确重建新全文。每篇保留完整source job、原文/新文、父、grade/genre/scope、源行/job/input/body SHA及原文证据。

两项保留意见：

- sequence64：“我伸手摸了摸冰凉的栏杆，上面还残留着白日里的余温。”同一触摸观察中的强烈冷感与余温未说明层次，建议局部简化，使感官表达清楚。这不是断言冷触感与相对余热在物理上不能共存。
- sequence91：“连照片都洗得不知去向”结果补语搭配破损，应明确是旧照片后来不知收到了哪里。

重点复核：69点开回放才听已录声音，征同意后保存；78明确师傅交还剪刀、回家再看爸爸剪纸，结尾院外磨刀声远去不再强锁师傅在原处；89降低专有针法和材质因果，保留可观察的正反面；93同学称呼及冒号/开引号现正确。“她笔下的故事”可选换成朗读的故事使角色更精确，不据此直接判换人或抄真实文学。

53仅改引号，舞台/逗趣读法保留。**更正此前独立裁决附注**：首句“教室里怎么就我们三个呀？”已经是提问，随后影偶转身；不能只把后面的“累吗”当唯一提问，因此撤回此前源卡顺序偏离附注。先前冻结收据保持原样；本次另存`prior53-card-note-correction.json`明确来源和更正，53语义accept不变。

部分源卡动作没有全部落实，例如57未明确画虚构乘客、62未明确云自己抽出后合拉链、63未明写分开晾干、76邀请弟弟方式、80未确认完全同一机位；这些在每篇收据中单列。内容可用不等于所有卡细节符合，更不能将卡的隐含要求偷写成已经发生的事实query。文学想象不充当物理知识；常规收放、动作停顿和视点省略不一律判矛盾。

首版收据：`data/balanced-writing-v1/body-batch-v9/last50-edits25-legacy-independent-v1/reviews.actual25.jsonl`

SHA256：`fa723eb77fbec6245624715a1ab435c248817831b0afa1d60ff0437c480da16a`。

## 阶段二：64/91 followup v2 全文复核

root另写两篇新版，本代理未编辑：

`data/balanced-writing-v1/body-batch-v9/last50-root-editor-followup2-v2/edits.actual2.candidate.jsonl`

SHA256：`b3a610c6dfcad6b5e2336eba55951faaba85943688ceee33c0d67066d2a2dd7a`。

64删“冰凉的”，余温观察清楚；91改“连当时的照片也不知收去了哪里”，搭配已通。已重读两篇原/新全文、原卡及所有后段，未发现新增明确角色/物品状态/因果问题。原操作先重建首版，再重放`operations_from_prior`抵达新版，不能误以为源`operations`单独已覆盖后续修正。两篇新版语义均accept，其余23首版不变。

补充收据：`data/balanced-writing-v1/body-batch-v9/last50-edits25-legacy-independent-v1/followup2-v2.reviews.actual2.jsonl`，SHA256：`a817779ce661bf6479741ce57a032e89beae867713503334e6769970ea0648af`。64新版bodySHA：`392d4c8d2f2afc930e521d99f8067d62ba215c91bff6fae2ced210a085a3a154`；91新版：`1603b7ecb921c25bcbeb9fb3f0f42e098e2b02f2e3b115ab098b75424139f3d4`。

## 复核命令与状态

```powershell
python data/balanced-writing-v1/body-batch-v9/last50-edits25-legacy-independent-v1/write_receipts.py
python data/balanced-writing-v1/body-batch-v9/last50-edits25-legacy-independent-v1/review_followup2.py
```

脚本均拒绝覆盖，已实际运行。独立内容复核完成，最新组合为原23篇accept加两篇followup v2。仍是**25同父，作品增量0**，不是27篇独立新作；原25首版的23/2计数不改。全部`training_ready=false`、`deployment=false`，后续最终query、去重、正式格式与训练包验收另行完成。无GPU、训练、环境或生产变更。
