# 皮影老师与琴弓两篇审稿争议独立复核

- 日期：2026-12-04，Asia/Shanghai。
- 问题：区分文学、舞台表演、日常话语与明确现实机制主张，避免将省略和修辞直接判为科学或物品状态错误。
- 范围：v9 首100输入 sequence53（body-v9-plain-0047，四年级写人《不怕空场的皮影老师》）与65（body-v9-plain-0075，五年级状物《细长的琴弓》）。年级为读写目标，不据此推算人物年龄。两篇原稿、原卡、完整生成job均已读；本代理未读 root 的 original051–075 裁决，也未编辑两篇。
- 根因：审稿口径风险是把文学语境中的拟人、逗趣、舞台扮演或合理省略当成字面科学断言。琴弓稿另有“为了贴合手掌”这样的明确用途因果，不能用文学修辞一概豁免。

## 独立结论

**53原作语义可用，格式待局部规范。** “空场正好，影子才大”可以是安慰孩子、突出影偶的逗趣话，不作为观众数量控制投影尺寸的物理知识；“哪怕台下坐的是星星”明确是假设。驴形影偶用来示范马儿跑，紧接“仿佛”骏马、末尾仍称“驴”，存在同一道具舞台扮演的可成立读法，不能直接判道具身份矛盾。没有证据要求老师始终站在幕布同一侧，不能由位置省略推断穿幕。关节具体操法未经专业核实，不据未写操纵杆硬判不可能。

53确有一处中文开引号后用了 ASCII 闭引号（U+0022），原正文没有字面反斜杠。仅作格式小修，**不计语义失败**。原卡“我提问后他让影偶转身”实际写成先转身、后询问累不累、再跳动，另列源细节顺序偏离；它不构成现实机制错误，也不因此隔离整篇。

**65明确需局部修改无据用途解释，另有格式和待核项。** “中间微微隆起，那是为了贴合手掌设计的弧度”中的“为了”是直接构造用途解释。官方资料将弓曲度与张力、弹性联系，并指出持弓处附近为弓根部件，不能把中段曲度直接教成贴合手掌。可只保留外形观察，不必换掉全部物象和比喻。[Yamaha 弓曲度护理](https://www.yamaha.com/en/musical_instrument_guide/violin/maintenance/maintenance004.html)、[Yamaha 持弓部件](https://www.yamaha.com/en/musical_instrument_guide/violin/trivia/trivia020.html)

“先用手指轻轻拨弄了一下弓毛”并非物理不可能，但厂家护理建议避免手指触弓毛；作为正面教师示范建议局部修，不升级成孩子自行拧动或机制不可能。其后同样有 ASCII 闭引号格式问题。[Yamaha 弓毛护理](https://www.yamaha.com/en/musical_instrument_guide/violin/maintenance/maintenance004.html)

“几缕极细的白烟”没有写发热、着火或燃烧。松香可形成白粉，护理资料也说明弓杆上会附着松香粉，支持粉尘的现实解释；但原文未说明成分，**本次既不确证是粉尘，也不判成摩擦燃烧**，单列待澄清。[Yamaha 松香与弓结构](https://www.yamaha.com/en/musical_instrument_guide/violin/mechanism/mechanism003.html)、[Yamaha 松香粉护理](https://www.yamaha.com/en/musical_instrument_guide/violin/maintenance/maintenance004.html)

“木头吸饱了岁月的油脂，所以拉起来才这么顺手”有岁月拟人、旧物用惯的读法；不是明确“油越多声音越好”。同时“吸饱了…所以”存在物质因果读法，未经证明，不能当保养知识放行；单列修辞/因果混合待核。可保留旧物熟悉感，后续若修应澄清为主观手感，不要求通篇删去文学。尾端“金属箍”究竟指调节螺丝还是其他部件不明，未提供图像，不能强行鉴定成 ferrule 后再定错。尾端螺丝确可调弓毛张力。[Yamaha 弦乐器护理](https://hub.yamaha.com/music-educators/instruments/strings-instruments/general-care-for-your-stringed-instrument/)

65的“只有老师能拧”是本课堂许可；孩子托在掌心不等于拧动。老师拿起后孩子“收回手”有省略伸手/收回观看姿势的读法，不足以证明物品瞬移。琴声溪流、沉睡小蛇、等待冲锋的军队、唤醒歌声等有明确修辞语境，不作为硬事实错误。

## 证据与复核

输入：`data/balanced-writing-v1/body-batch-v9/first100-full-review-input-v1/all100.full-review.input.jsonl`

SHA256：`e428ec56cb2aaa864a6ff782ca3137e98f17063240afa154b936e6d120858af8`。

新收据：`data/balanced-writing-v1/body-batch-v9/disputed53-65-legacy-adjudication-v1/adjudications.actual2.jsonl`

SHA256：`d76884a198b31c947bbbfb0c90d134840c247c929bc51366da322b76d8e2579f`。

收据保留两篇全文、完整source job/raw record、父/grade/genre/scope、原输入行SHA、body/job/model input/source file各SHA、29个逐句原文offset与判断、primary来源及限制。核验与冻结命令：

```powershell
python data/balanced-writing-v1/body-batch-v9/disputed53-65-legacy-adjudication-v1/write_receipts.py
```

该脚本拒绝覆盖；已执行验证完整job、实际模型输入、原raw对应行、原文件hash及body hash；所有句子逐字重建原文。53 bodySHA为`5d4b9fe8e60333656199b20947274b03c29a9b9efbb719af7dce451a3728f32b`，65为`b94b9d515e7ad7f6a1807998ad3ff052c81ab819bfd86aa8c799c09017e161c3`。

## 状态与限制

状态：本次审稿准则争议复核完成；专业细节待核已明列，没有假称全专家审稿。审稿者是 AI，不是人类弓匠或皮影专家。未更改原源、初稿裁决或候选；无GPU、训练、环境操作。两篇仍为同两个父，不新增作品数；`training_ready=false`、`deployment=false`。后续局部改稿需另存diff并由非作者独立全文复核。ASCII引号修复不计正文语义失败。
