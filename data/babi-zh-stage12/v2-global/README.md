# bAbI 中文课程的旧世界前缀过滤视图

2026-11-28。本目录由 `scripts/filter_babi_zh_prior_worlds.py` 从不可变的 `../v1` 生成，仅做语料筛选，没有运行模型。原始来源、CC BY3.0许可、致谢、字典、官方train/test及独立标签审计仍保存在 `../v1`；没有重新下载或改变原包，也不是新增官方语料。

全局只读审计 `docs/babi-zh-global-overlap-review.md` 发现两个训练故事的较早前缀与一个已打开的旧世界相同。保守排除 `qa18/story226`、`qa18/story563`，并闭包排除共享当前/root世界的记录，防止从另一个视图重新引入。实际只移除大小两步训练2题（是/否各1），无需额外重平衡；开发与holdout没有修改。语料的名字保持的完整世界/root世界与已登记旧集零重叠；这不是对所有未知历史或任意名称无关图同构的绝对新颖性保证。

|课程|train|dev|holdout|
|---|---:|---:|---:|
|大小一步（二类）|512|138|134|
|大小两步（二类）|510|192|192|
|信息一步（三类）|768|288|288|
|信息两约束（三类）|768|288|288|
|唯一问题合计|2558|906|902|

direct/proof与stage合并文件是同题视图，不重复计算。每条保留的记录与v1原记录语义及字段一致。模型仍须实际训练并自由生成测评，数据审计不等于能力达标。大小原题没有未知类，不能据其二分类分数宣称原三类大小任务已解决。

复现（新输出目录，拒绝覆盖）：

```powershell
python scripts/filter_babi_zh_prior_worlds.py --out data/babi-zh-stage12/replay-global --exclude-story qa18/story226 --exclude-story qa18/story563
python -m unittest discover -s scripts -p test_filter_babi_zh_prior_worlds.py -v
```

manifest记录源manifest哈希、脚本哈希、排除闭包和所有文件SHA256、split、format。词表/persona从v1逐字节复制。仅使用官方train构建的课程，官方test仍只留在v1参考目录，禁止投入训练或开发调参。holdout只在开发集选定最终候选后做一次模型验收。
