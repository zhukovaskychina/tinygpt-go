# 当前写作父作品/选中文本版本机械整合

日期：2026-12-04。问题：各作文批次、同父正文修订、两种自然问法及旧1939原文并存，直接相加会重复计父或把已审改编Q套到未匹配原文。处理为纯CPU机械索引；没有重新读评正文语义，没有改任何原文/问法/冻结文件，没有GPU、学生训练或部署。状态：本次索引及机械验证已完成，最终课程选择/分组/编码/曝光待root确认。

## 选中文本及同父版本检查

输出新目录 `data/balanced-writing-v1/current-writing-version-ledger-v2/`。

| 选中来源 | 唯一父 | 已有QA消息行 |
| --- | ---: | ---: |
| 用户format-only原1939 | 1939 | 1939 |
| 已审337自然Q，排除4个旧原父的改编 | 333 | 666 |
| 旧base429中337之外另92，精确解引用 | 92 | 92 |
| v8当前raw正文（自然Q pending） | 183 | 0 |
| v9四批93/93/91/93 | 370 | 370 |
| v10两批97/98 | 195 | 195 |
| v11首批97 | 97 | 97 |
| 合计 | **3209** | **3359** |

原1939输入SHA `1df5b8b0d5df40112b287ffe9723ae55a0a0e1a385b21f50265244aad27da6e2`，每行messages实际逐字核对 `plan/legacy.sources.jsonl` 的 `original_row.messages`，全部相同。严格选择原messages，不用任何之前校订稿；原人工hold和语义未审不阻本次用户format-only保留，同时也不把原文认证成全内容正确。许可归属按源BNU研究/教学用途保留，未扩大到8119。

查实际429账本得到337+另92，另92有13个v5 root13、75个v7 minor79、4个v7 root4；当前正文、最终Q、源rowSHA与精确收据链均可重放，已纳候选索引，不再仅“待解析”，也没有把429再整体叠加337。旧429行及其14个同父替代版本指针均保留为历史版本清单。

发现并经root确认：legacy-0105/0277/1357/1811四个原父同时有已审表达改编，故保原1939而不选其4个改编正文/8条Q；不能将改编Q挂回不同原文，也不加新父。另body-v7-plain-0177的base旧正文与query-fit v3最新body324修正不同，选新正文SHA `9396b7fb3b119a9aa2f67e04be7af5ab76bb0f3e3d84a86c2bc60bc27c233116`及新收据，旧版只保历史。共5个base父的旧正文不作为当前版本。

3550为全部输入候选行（含8未选改编QA和183无Q正文行）；选中3542候选行中3359有既有messages，183只有正文。共有1420条非legacy既有Q派生行，其中333父各2问是同父替代问法，不增加作品数。没有新编未来Q；v11后100/v12未完成不提前加入。

## 来源、grade、scope与split身份检查

122份实际读取的源文件在构建前冻结SHA/大小，构建后和独立回读均复核不变。所选源行、canonical rowSHA、原父、正文raw/既有单段派生SHA、Q SHA、收据的实际文件/行/正文与Q SHA逐项绑定。旧base个别收据仅记编辑版本document_id：初版v1留下4条机械pending；新v2按所选source中精确document_id及正文SHA连接原父，非前缀猜测，全部解消，v1保留不覆盖。

年级：G1=734、G2=620、G3=581、G4=513、G5=477、G6=283、未知=1。未知原源legacy-1593/G0保持未知；目标读者grade不改成人物年龄，不调整年级补配额。

scope按来源原声明分开：完整声明1037父、低年级短写话213父、独立片段/素材20父、旧1939未逐篇内容分型所以unknown1939父。完整声明不是本轮新语义/情节独立认证，不能把短写话一概计完整长作文。完整声明的高年级G4–6为856父，其中183个v8无最终Q。现有train身份中完整声明302父、高年级完整267父；不把所有pending split自动划train。

保留历史split：train387父、opened-dev14父、construction-isolated24父；旧1939待统一分组1939父，v8未定183父，v9/v10/v11最终group split待冻662父。没有将已打开开发/构建隔离身份转盲测，新的文件名或SHA亦不改变打开身份。

## 格式、精确重复与同Q检查

实际3359条user/assistant消息行：六标签、CR、LF、替代字符、640留出名命中全部0。完整raw正文的CR/六标签亦0；其中1102父保留原段落LF，raw不冒充可直接喂单段Go的训练行。原183 v8没有被本轮静默压平或造Q。旧base plain20去全部空白是历史已冻派生，仅按原SHA复现，未扩散成新统一正文改写。

精确messages重复0组，跨父raw正文SHA重复0组，去空白正文SHA重复0组。SHA唯一不证明剧情独立，未做近似正文人工语义审。

发现3组开放作文同Q异文，原337来源已说明允许多种有效作品，不机械当事实冲突。实际一组 `body-v5-5-011` / `body-v5-5-047` 跨train与opened-dev，必须交root在最终group split处理；本轮不改split。所有组均存 `mechanical-shared-query-groups.jsonl`，没有新全文语义复审，因此同Q“事实冲突数”保持null，不能宣称已证明零冲突。

## 字符量与有效row预算

唯一父raw正文1,564,363字符（含原段落/空格），去所有空白内容字符1,556,403。按完整scope声明的raw正文446,323字符、去空白内容438,854；旧1939未知scope raw正文1,086,391字符，不冒称全部已确认完整作文。

已有3359 QA消息内容合计1,659,254字符，其中assistant内容1,567,944字符，包含同父多Q导致的重复正文曝光，不是新唯一语料量。3359条已有消息内容均≤2048字符，最大907；这只算content，未加persona/角色/BOS/EOS及最终字符词表编码，不是最终2048编码通过。

当前仅693条QA行有旧train身份（对应387父，含同父多Q）；大多数split尚未最终冻结。最终编码row预算null、正式可训row0、曝光配方未选。不能以字符上限或索引完成声称已满足6000独立作品/3000高年级完整作品、学生能力或生产交付。

## 可复现证据与冻结SHA

构建 `scripts/build_writing_current_version_ledger.py`，只写新目录，拒绝覆盖；独立机械回读 `scripts/verify_writing_current_version_ledger.py`。构建于05:02:31+08:00结束，回读于05:03:46+08:00结束。

```powershell
python scripts/verify_writing_current_version_ledger.py data/balanced-writing-v1/current-writing-version-ledger-v2
```

该命令已真实成功运行；冻结验证文件只写一次，重复运行会拒绝覆盖。验证包括122源文件及全部输出SHA、3209父、3359选中消息、183正文待Q、8未选改编、原1939完整messages相等、原/派生正文与Q SHA、来源canonical行、grade/split、精确重复和格式门。不是新增正文专家审或模型能力评测；未改Go训练/推理代码。

| 文件 | SHA256 |
| --- | --- |
| parents.selected.actual.jsonl | 74d4b6db0df5bfed5c5064d1a5d18cbfebc418839fddb8782c2281ebf51f89e8 |
| rows.current-candidates.actual.jsonl | c1d861fdb60b0a3420082599194be002bba4f6d8ceb2974f6a86436000d2ed26 |
| same-parent-unselected-adaptations.actual8.jsonl | 559ccf6975ea55e6fdd4df5da2dd155ebc28c1b882fadb092e6200b50f6f4ac6 |
| base429.previous-version-inventory.actual429.jsonl | 330ce184a9011e64d944891d17813c0ecc20ebbb199e13e794a2ea2d9978f17c |
| summary.json | 0da7cb2736ecb318750324a50d6287c367f7d35884c017a2a4e96503f9e695d0 |
| source-file-inventory.json | ef103d1a1c3df659fcc2dc574cfde503a2c96bafe08ce8c8a6da660b3d49c8e4 |
| independent-mechanical-readback.json | 299c553883bb4d0905201fac7e888843d8ac3ddd33d2bc2179e3cd40c7e4cc5f |

下一步由root确认最终课程选择、同Q分组和旧opened身份、最终编码适配及曝光。没有以本任务重新开启旧1939逐篇校字/复审，也没有GPU/训练行为。
