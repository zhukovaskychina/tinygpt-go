# 2026-12-03 实际多轮课程审计

日期：2026-12-03。

## 问题与范围

用户要求核对实际多轮语料与能力，而非仅验证角色交替或目录存在。只读审计上轮回放、PRIMARY综合来源及实际选入v2；新增离线审计脚本与输出，未训练、未GPU推理、未改composer、模型或冻结语料。`UNVERIFIED`表示没有可靠机械语义解析，不等于错误。

## 原始来源与数量

| 来源 | 总行 | 1轮 | 2轮 | 3轮 | 4–8轮 | >8轮 | 多轮合计 |
|---|---:|---:|---:|---:|---:|---:|---:|
| units-contract-replay-v1 | 188076 | 109014 | 58336 | 555 | 20171 | 0 | 79062 |
| PRIMARY twohour-chain-notags-v1 | 934519 | 731352 | 106087 | 10690 | 86390 | 0 | 203167 |
| elementary-comprehensive-v2 | 457727 | 330855 | 105015 | 971 | 20886 | 0 | 126872 |

轮数指完整user/assistant对，工具结果也被编码成user轮，不能全部解释为人类连续对话。

源训练文件SHA256依次为：

- replay：`0c721cd4f668b4f7e358b2c561eee0ea3f18fec812ff38fd1c5e00ab3e83a7c9`
- PRIMARY broad：`b1f8baf934265a3bcd85ebcdce01b74a6a96fec50eb350fc918eff03afe99ba7`
- comprehensive-v2：`25eb2bd34f8732f0d6892621b92243fa3bad429d9cdcdaa01109faf35ee04260`

精确规范化多轮对话数分别79062、203167、126872，均无精确重复。数字归一后的完整对话骨架分别2157、30674、2961；这不是已证实独立语义场景数。旧replay全部79062多轮缺少conversation_group/scene_group/group/case_id，仅有行ID；broad缺140748，v2缺65113，不能把逐行hash当场景划分证据。

## 实际语义发现

v2的language_dialogue总58465行，其中55176多轮，来源kind分别：followup17888、correction15112、ellipsis11590、math-chain4727、story-chain3534、short-multiturn2196、multi_turn129。它们主要是算术追问/故事数量状态与少量通用对话，不能仅因科目名就声称覆盖用户姓名、宠物、改名、更正及代词绑定。

窄解析器实际检出：replay有1处用户名字声明，是第87381行订机票对话“我的名字是李华，我用信用卡支付”；之后没有问名字，因此不是可验证的保留场景。broad及v2未检出支持格式的用户姓名/宠物声明与查询链；三源均未检出可机械核验的用户姓名/宠物更新绑定任务。这里是窄规则的覆盖缺口证据，不证明所有自然表达绝对不存在，未识别表达保留UNVERIFIED。

broad有8770次助手身份查询、13547次助手父亲查询、9086次固定人设回忆信号。助手名字/父亲名字可以直接由persona得出，不能当用户身份记忆。“不对，是898减238”一类纠正把操作数完全写在当前问题里，也不是必须读取历史的试题；自包含算术纠正replay14665次、broad19957次、v2 19839次。

真正可机械核验的历史依赖例子包括：上一答案再加一个数、回到原始苹果数量的假设、工具调用与后续结果。三源分别通过102623、199084、148279个历史依赖局部检查；这是检查次数而非独立场景数，包含工具协议，不代表整段语义全部正确。未检出这些支持模式中的算术/绑定冲突，未支持任务不判正确。多轮行语义分类：replay局部可验76688/UNVERIFIED2374；broad局部可验159253/UNVERIFIED43914；v2局部可验123616/UNVERIFIED3256。

真实例子与源行号、metadata、全部轮次、机械核验见 `out/elementary-comprehensive-20261203/multiturn-audit.examples.jsonl`，不能凭“刚才”“他/她”等表面词就判对错。BELLE例子有机票预订成功、随机词解释等内容，仍需单独审查任务真实性、工具权限与小学课程适配。

## 编码、监督、停止与实际曝光

从冻结的torch_train.py用AST仅抽取现有纯encode_row函数，未import torch。字符等价encoder独立核对全部角色分隔、每一个assistant内容及结尾换行监督、最终EOS监督；按capability/kind/轮数桶抽查replay14行、broad34行、v2 22行，均通过。EOS只在整段会话最后添加，各assistant轮的换行均监督。源hash与persona记录在审计JSON。此检查是选定样例的真实编码路径，不是假定全部mask都已逐token运行验证。

全量按字符token精确计算含BOS/persona/问答角色/换行/EOS的长度：replay最长1024，broad946，v2 1153；v2 335行超过1024、0行超过2048。未做新旧词表OOV核验，因此不能仅凭长度允许开训。replay全部188076行含开头任务标签；broad与v2均0行，不能据此认定旧模型自动适应无标签。

额外发现v2 7条user内嵌换行，Go EncodeDialog会拒绝。已重新核对7条全部是单轮reading，源行114528、177215、279821、374922、397534、423627、450433；126872多轮中内嵌换行0条。114528/374922为详细连环凶杀阅读来源，其他5条为带重复“？是什么时候去世的？”脏前缀的丘迟段落，属于真实内容/小学适配风险。已交由主代理，新v3独立生成并保留v2；本记录不声称暴力/重复问题全量解决。

实际上一轮曝光另核对 `out/units-contract-20m-20261203/candidate/mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json.meta.json`：checkpoint SHA与下方转交场景一致，steps_done2000，batch240，seed42，回放文件SHA与本次一致。math/reasoning/chat/tools/cot的unique_rows_seen均等于库存，max_exposure1；essay4076条全部见到，152条一次、3924条两次。因此本轮replay不是仅候选库存：包括79062条多轮的回放均至少实际消费一次。源码/种子/逐源曝光hash已由训练记录保留；不据此推断模型学会。

## 转交的侧聊实测，非本次独立复跑

以下由主代理转交，本审计未加载权重或重跑。检查点 `mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json`，SHA256 `aa71ff57d0655c3db0d82cf7235f4a6b4c86d3fbc78a2687bc565b645746586b`。时间2026-12-03T17:20:27+08:00；FP32 greedy、原persona、逐轮128 token、真实rolling历史：

1. user：“【对话】我叫小明，我的小狗叫豆豆。你能记住吗？” assistant：“我爸爸的名字。”（prompt67，生成7）
2. user：“我的小狗叫什么名字？” assistant：“我爸爸叫zhukovasky。”（prompt90，生成15）
3. user：“那我叫什么名字？” assistant：“我叫乌拉尔的野兔，读小学三年级。”（prompt119，生成16）

转交描述为EOS/换行停止，未提供各轮具体哪一种，故不补造。均未撞128 cap，此场景失败并混淆用户/助手身份，不能解释为截断；也不能外推为全部多轮能力为零。独立保存于 `out/elementary-comprehensive-20261203/multiturn-audit.transferred-chat.json`。

## 待实施的场景级滚动验收门

分别覆盖用户姓名与助手人设区分、宠物、改名/更正、回指与干扰、算术状态及工具状态；2/3/4–8/>8轮各单报，缺少桶不能用其他桶代替。建议每族每支持桶至少100个独立场景，先冻结场景、实体池、模板、金标、源码和SHA。训练拟合、已打开dev、封存新场景分开。

同一场景执行三种条件：完整rolling历史；去掉早期事实但保留当前问题；置换成另一份有明确不同姓名/数值的历史。滚动必须使用模型自己生成的前文。去历史后若缺信息，不得继续要求原先小明/豆豆，需按信息不足判分；置换历史必须独立重算金标，同一个末问的两份历史应产生不同正确答案。固定persona本身就能回答的题不能通过这个反事实历史依赖门。

建议待审定绝对门：身份/宠物及最新更正逐题≥95%，完整场景全轮正确≥90%，反事实成对整组全对≥90%，去历史时不凭空输出原隐藏值≥95%，严格格式/实际停止≥99%，用户/助手身份混淆≤1%。这些是本次提出的候选验收目标，不是用户指定或已通过的分数；开评前必须审定冻结，未实施不报pass。另报答案条件CE、原文、长度cap与4–8/>8轮分项；六能力任一冻结指标回归>5点阻断交付。

## 复现与状态

命令：

```powershell
python -m unittest discover -s scripts -p test_audit_multiturn_course.py -v
python -m py_compile scripts/audit_multiturn_course.py
python scripts/audit_multiturn_course.py --source replay=data/units-contract-replay-v1/train.jsonl --source broad=D:/workspaces/GolandProjects/tinygpt-go/data/twohour-chain-notags-v1/train.jsonl --source comprehensive_v2=data/elementary-comprehensive-v2/train.jsonl --persona out/units-contract-20m-20261203/reference/persona.json --encode-source out/units-contract-20m-20261203/reference/torch_train.py --out-prefix out/elementary-comprehensive-20261203/multiturn-audit
```

4项测试通过，编译检查通过，全量审计退出0，输出同名前缀json/md/examples.jsonl，拒绝覆盖。脚本对未来单源版本可独立使用新的`--source`及`--out-prefix`，无需重复审计旧两源；v3若仅删除7条单轮reading及修改9条单轮作文，可绑定新hash并增量验证多轮集合不变，保留本v2报告。

根因：用户绑定失败的模型内因未定位。已有证据支持“存在大量多轮”与“用户身份/宠物更新课程不足”可同时成立，不能归因容量或仅凭多轮总量判已解决。

状态：实际语料与编码审计完成；语义只部分可机械验证，课程与滚动验收仍not_ready。未训练、未部署、未声称多轮能力通过。

## 最终v3的独立增量适用范围

v3出现后仅重新流式读取v2/v3两份实际train，不重跑replay/broad，不覆盖上面的完整v2审计。报告为 `out/elementary-comprehensive-20261203/multiturn-audit.delta-v3.json`。

最终v3 train SHA256为 `2a7fad82501ee76dd7aee4a07c01e63b450672987b2a3d8cd5549695c589873e`，manifest SHA256为 `cd1e03f62c979c1b558f2e3f083c5e18ec1db7e44ced3511df31b5b9f1429082`。两版实际train SHA均与各自manifest吻合。

独立结果：v2 457727→v3 457720行；两版均126872条多轮。按完整规范化messages内容计算SHA256 Counter（保留重复次数），以及subject+scene Counter，两版完全相等；多轮增减均0。因此本次v2完整多轮内容审计的范围可延伸到该SHA的最终v3，不能延伸成模型能力已通过。

单轮按subject+完整user消息hash配对：恰好删除7条reading，恰好修改9条writing；9条均只删除assistant结尾后缀，实际为8条“总”和1条“（总”，是旧v2处理遗留的footer碎片；未改user问题、未新增单轮。两个文件角色交替均合法，v3全部消息内CR/LF计数为0。完整delta的12项核对均通过，详细源行、旧/新作文末尾与被删除后缀见JSON。由此只确认指定换行兼容修正与9个footer目标修正，不声称阅读暴力、重复脏文本、作文内容质量或其他语义风险已经全量解决。

最终状态仍not_ready：缺少已验证用户身份/宠物更新课程与场景级历史反事实验收，当前没有新训练或模型复跑。
