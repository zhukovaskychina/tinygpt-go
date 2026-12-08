# 公开语料、背诵与多轮状态监督方案审阅

- 日期：2026-12-02（Asia/Shanghai）。
- 问题：审阅公开数据盘点及“规则与记忆分开训练、中文状态监督只能自造、诗歌必须换 8,158 字表/4K 新模型”的建议。
- 根因：检索遗漏中文任务型对话与话语补全数据；把训练目标/评测口径的区分推导为训练参数必须隔离；状态更新与假设分支未定义；把一个选集的词表规模和模型配置能力当作全量语料要求及已验证能力。
- 处理：浏览官方仓库、论文、许可证文件；只读检查本项目诗歌 manifest、词表 manifest、模型 context/位置参数实现。新增本记录；未下载或接入训练数据、未编写生成器、未训练或部署、未修改现有文件。
- 状态：主要方案错误和公开数据遗漏已定位；具体数据包的完整质量/许可审计、状态生成器设计及六能力/4K 评测均未执行。

## 核心发现与证据

1. 数据来源和验收应分开记录，但不要求最终权重分开。按仓库单权重合同，可以独立造数/分任务消融，最终用混合或带回放的阶段训练，并分别报告规则、背诵、多轮状态、六能力结果。不能只训完一种再纯训另一种，并用多个权重拼交付。本文不确定最佳混合比例或训练顺序。

2. “公开中文状态/指代监督基本没有，必须自造”不成立：
   - [RiSAWOZ 官方仓库](https://github.com/terryqj0107/RiSAWOZ)：11,200 段人际中文多轮、超过 150,000 条 utterance、12 领域；含状态、对话行为、指代和省略标注。[论文](https://aclanthology.org/2020.emnlp-main.67/) 与 README 相互支持。README 的 Data License 明确数据为 CC BY-NC 4.0；仓库 MIT 标识不能代替数据许可。
   - [CrossWOZ 官方说明](https://raw.githubusercontent.com/thu-coai/CrossWOZ/master/README.md)：5,012/500/500 段 train/valid/test；有 user_state、sys_state_init、sys_state。后两者分别记录首次忠实约束查询和最终可能放宽约束的查询，转成状态 gold 时不能混用。它覆盖任务型状态跟踪，不等于大小多跳/算术的现成训练集。
   - [Utterance ReWriter 原论文](https://aclanthology.org/P19-1003/)：有人工恢复指代/省略的中文对话监督。[腾讯官方数据介绍](https://ailab.tencent.com/ailab/nlp/dialogue/) 搜索结果另列 Restoration-200K；其完整页面本次 502，未据此认定可下载状态或具体许可。补充资源存在不意味着可原样混训，仍须核验实际数据、切分与任务适配。

3. chinese-poetry 可以作为背诵文本来源，但“需要自己从全唐诗筛出唐诗三百首”遗漏了现成文件：[全唐诗/唐诗三百首.json](https://github.com/chinese-poetry/chinese-poetry/blob/master/%E5%85%A8%E5%94%90%E8%AF%97/%E5%94%90%E8%AF%97%E4%B8%89%E7%99%BE%E9%A6%96.json)。本次确认文件存在，不把文件名当作正好 300 篇、文本全部正确或特定选本完全一致的证明。[全唐诗说明](https://raw.githubusercontent.com/chinese-poetry/chinese-poetry/master/%E5%85%A8%E5%94%90%E8%AF%97/README.md) 明示繁体存储及仍有错误；背诵需固定版本、异文、标点、繁简规则与作品 ID，不能仅清洗后就称权威逐字 gold。

4. 多轮例子的“那如果小红再给他 3 个呢？”是条件假设，应回答“如果给了，就有 6 个”，不能未经确认把现实状态从 3 更新成 6。应区分：真实事件更新、历史纠正并重算、假设分支并保持原状态、信息不足/指代歧义。状态和指代可以成为独立监督目标，不要求正常用户回复每次都输出完整状态表。还需评无 gold 状态提示的正常自由生成，以及 assistant 预测错误累积的多轮执行，避免只报告给定正确历史的单轮结果。

5. 反事实对需要包含两类控制：改变关键事实后答案应变；改变无关事实后答案应不变。若每次改动都强制答案变化，会形成“看见纠正就改答案”的捷径。训练/留出按整段场景隔离是必要约束；名字、结构、问法等 OOD 维度宜分层评，不能全同时变化后只报总分。

6. 背诵验收至少报告字级正确、整篇精确匹配、漏句/重复及正常停止。对已训练作品换问法/前缀继续生成可以检测调用鲁棒性，应单列；不能宣称未训练新作品的全文输出属于已学到的记忆。规则则需要未训练场景和反事实验收。记忆目标允许有意重现已见文本，不应把规则任务“尽量只过 1–2 遍”的经验未经对照机械套给逐字背诵。

7. 本地 data/poetry/v1/manifest.json 的 8,158 字表属于唐诗/宋词/元曲各 300 篇的已有选集；它不是全唐诗、楚辞、论语的完整字表结论。应先对所选版本重新做 OOV 与序列长度统计，再判断扩词表及权重迁移，不能直接推出必须从零训练新模型。

8. internal/model/gpt.go 已允许 context<=4096，并存在 ALiBi 开关；tools/torch_gpt.py 为普通配置使用学习式位置 embedding。配置上限不证明某个现有 checkpoint 能处理 4K；改变学习式位置表长度也不是纯修改配置的已验证迁移。一次全文背诵需按实际 tokenizer 统计提示、历史和目标长度，分段背诵与完整长上下文验收须分别报告。

9. [LongBench v1 官方说明](https://raw.githubusercontent.com/THUDM/LongBench/main/LongBench/README.md) 中多数任务平均长度为 5k–15k，LongBench-E 另含 0–4k/4–8k/8k+ 分层；[LongBench v2](https://github.com/THUDM/LongBench) 为 8k–2M words。不能笼统用“LongBench 做 4K 验收”，需锁版本和适配子集，并按本项目 tokenizer 完整输入计数，标明截断、答案证据保留、输出预算，不宣称与官方全量等价。

10. 许可表不能当完整核查结论。已确认 [C3 的 license.txt](https://raw.githubusercontent.com/nlpdata/c3/master/license.txt) 存在，明示仅限非商业研究；不能写“无正式许可证”而略过现有条款。RiSAWOZ 同样体现代码许可与数据许可不同。CLUEWSC 的原仓库未见明确许可，不能由“未知”自动推导“本地研究已获许可”。本次没有对所有表列数据的数据包级权利进行核实；ProofWriter 上游数据入口重定向到 zip，未全量读取，不复核其“50 万题”及许可数值。

## 对下一步顺序的判断

先明确三类目标各自 gold、切分和指标，审计 RiSAWOZ/CrossWOZ 对当前状态任务的适配，再补自造数据中的可执行状态、关键/无关改动及假设分支；背诵从目标选本的小规模高质量清单开始，统计字符与完整输入长度。最终在同一个候选权重上保留旧能力回放并验收。本文是审阅意见，不视为用户授权实施或确定训练顺序/超参。

## 验证范围

公开资源通过 web 工具打开官方页面及论文；部分 GitHub 目录和腾讯页面访问失败时，用原仓库 raw README 或论文交叉检查，并保留以上限制。未运行模型或推理探针；未修改生产代码，未运行 Go build/vet/test。代码测试和推理能力均无本次“通过”结论。

本次未使用训练 checkpoint，因此不产生 checkpoint SHA256、训练 epoch、训练完成时间或六能力矩阵。相关本地输入哈希见下表，用于固定审阅时看到的 manifest/实现版本。


| 本地输入 | SHA256 |
|---|---|
| AGENTS.md | f6107feb8da02a8aed0cd9614d12a9c992d741e70d119b89b4bc8271f521b458 |
| data/poetry/v1/manifest.json | 1a4c82fa6894ad33e8d35e74674c8ba07295d97dbeb9ef0a24e50dde86756ca2 |
| data/vocab/unified-v1/manifest.json | 1064194f62b62424608d15a85d60be4029c40d03759b8c70ef9bd74fd4970161 |
| internal/model/gpt.go | 518458726ea498cb3a2dd60919029164baf05a4dbc253900b3fe4768342a34aa |
| tools/torch_gpt.py | 0ddce756da3fb498ec33e0485345cea20478e6c3487bb3083aa559ed748f8b15 |
