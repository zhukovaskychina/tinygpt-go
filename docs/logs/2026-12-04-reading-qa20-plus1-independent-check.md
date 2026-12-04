# 2026-12-04 阅读QA20修订及食堂1题独立核查

日期：2026-12-04（Asia/Shanghai）。问题：teacher生成的阅读题虽可解析和EOS，仍可能把原文已给信息答成未知、混淆动作主体和顺序、把词语比喻解释成外部事实，或引用字串不逐字。root已经全文复核44题并修订20条，本次由非本次阅读Q/A及root修订作者的AI代理核查20条，另核查006-q2，不扩展原44其余题或旧1939。

根因：已观察到的教师题意和证据偏差不能用JSON有效、句子相似或自身reason代替内容验收。本次是已打开修订样本核查，不是封存测试或教师全库可靠率；源作文内容与原卡并不因此重新认证。

## 20条修订QA

输入：data/reading-reviewed-prose-v1/pilot24-frozen-v1/root-fulltext44-and-editorial-v1/edits.actual20.candidate.jsonl，SHA4f44011aa1e749c22cacc84b40ed31fa350613514e9e1fdde8fd4fa06ea87cca。root原44收据SHA d2d4313bd0bc1f2ada2cf902bab8f5acd547feb7dcbd726e884b125e8f0d0394。

结果：20条修订可接收，分开口径如下：

- 6条仅证据字串改动（001-q2、008-q2、012-q1、015-q1、018-q1、021-q1）：确认Q/A/kind/reason未改、root原收据明确批准原QA内容，并校验新引文字符与唯一位置。此6条继承root原QA语义批准，本代理不宣称重新对这些QA作整篇独立内容复审；其独立语义pass字段为null。
- 14条语义改动：实际全文阅读12份对应完整源原文（017、023各两题共用同篇），核问题、答案、证据与已知/未知边界。月日、绿萝最初种植日、咖啡磨购买年确实未给；小明擦拭、草地中不同主体动作和木牌最后立直前步骤都有原文支持；情绪与静谧、滋滋声的解读留在语境，不添加物理机制。
- 009-q2的源是规则介绍而非某日实玩记录。问月日答未知成立；收据明确不由“这次”认证发生过特定场次，也不从举例生日蛋糕推出日期。可选问法优化未写成新候选或新的通过版本。

## 食堂006-q2

实际完整原文与原题已读。新独立裁决hold：题面“文中提到的‘阿姨’具体是哪一位？”未把未知字段限定为姓名。原文能按动作指出端着盛菜铁盆上菜的阿姨，虽然没给姓名；不能要求读者把“哪一位”唯一解成未给个人身份。建议由编辑另建“食堂里端菜的阿姨叫什么名字？”并另核；本代理没有改候选后自批。root原accept收据保持原样，独立hold另存，不逆改历史。

## 证据与状态

新收据目录：data/reading-reviewed-prose-v1/pilot24-frozen-v1/qa-independent-20plus1-essay-scale-v1/。

- reviews.actual20.jsonl SHA7f61a375297cc741cf7bdc701a8f8afc7f7c198a5c9b397dcf5480034c848770。
- review.extra006-q2.json SHAb40414a56ce30a0061bcae8c95494f2f64f2b7c3105a43082d90ee322da7ec8f。
- 复现绑定校验：python data/reading-reviewed-prose-v1/pilot24-frozen-v1/qa-independent-20plus1-essay-scale-v1/freeze_reviews.py（输出拒覆盖）。它核实际候选与源44行一致、编辑字段实际before/after一致、源bodySHA、parent/grade、学生messages、教师job/input双hash、实际raw/jobs文件SHA与EOS；所有非空引文均有唯一逐字位置。语义理由是代理实际阅读判断，程序不是语义判分器。
- 六marker与held640在20条学生user/assistant文本所有位置均0。新写作父增量0，原文/grade/父与冻结源未改，未重审其作文质量。源父同分区、student codec/Go实际停止仍未由本次QA核查通过；teacher EOS不代替学生停止。

状态：本次20+1核查已完成；20修订QA接收，006-q2保持hold等待有界题面新版本。training_ready=false，deployment=false，无GPU/学生训练。
