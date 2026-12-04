# Belle 官方分页快照及较长自然对话候选初筛

日期：2026-12-03 至 2026-12-04（Asia/Shanghai）。状态：来源获取部分完成；编码核验已完成；内容审核未完成。`training_ready=false`、`deployment=false`。没有 GPU 操作、教师/学生推理、学生训练、权重修改或部署。

## 问题与合同

历史 Belle 筛选有单消息 100 字、总消息 300 字、2–4 轮等约束，不能据此判断 2048 上下文下较长自然对话的可用量。原 990,032,546 字节源文件未重新完整获取。本次使用 root 冻结的官方 Dataset Viewer `/rows` 计划，建立**新的分页 HTTP artifact 身份**，不声称通过原 990MB 文件 SHA。

输入计划：`data/course-expansion-sources-v1/belle-viewer-snapshot-v1/download-plan.json`，SHA256 `2ee3c36f0cd85fceb9d9cd99048cffdbe6862e9ea8ffda68cfbf46d4408655e4`，未修改。固定 dataset `BelleGroup/multiturn_chat_0.8M`，revision `dc32eb8955e10ae1cd4189a50a566ef8f8254a65`，总行数 831036，200 个 offset × 100 行。仅 `/rows`；没有 filter 接口、换账号、代理绕限或 GPU 来源获取。

## 阶段一：来源身份与真实获取

新增 `scripts/freeze_belle_viewer.py`，SHA256 `268306d3b4260b9833a5ef22e3387393c64f440c317d18b485de757edc6d623f`。4 并发、15 秒超时、每页至多一次重试、每 10 页打印进度。逐页校验 HTTP 200、`x-revision` 精确一致、`partial=false`、总行数、100 行连续 `row_idx`、`truncated_cells=[]` 与原始三个字符串字段。成功和失败的原 body 字节、完整响应头字段及其序列化文本、SHA、开始/结束时间、尝试次数均保留；无响应的网络失败只记错误，不能伪造 HTTP 内容。既有成功页只读核验，不重复请求；独占锁防重复获取；输入/code SHA 漂移拒绝续跑。

旧文件路径在计划中只有文件名。首次本地前置校验发现 worktree 的 CRLF 文件与计划 SHA 不一致，发生在任何 HTTP 请求之前，未放松 SHA 校验。root 明确实际冻结源位于 `D:/workspaces/GolandProjects/tinygpt-go/data/belle-dialogue/v2/candidates`。改为显式指定此只读目录后，原字节 SHA 全部精确匹配：

| 文件 | 行数 | 原字节 SHA256 |
| --- | ---: | --- |
| train.jsonl | 2986 | 7e3f29d8aff1cebdb33932cb948bf838fe693ebd34748ca3113f2a036f67fbf8 |
| dev.jsonl | 373 | 069f510dd4980e578991dc303d42281d1abc6ef8158888099321b501df864923 |
| source-holdout.jsonl | 373 | 4695a19ebfb0984998f4118bfd938980dc7bebcb5ccff4db8837ad0289bc62d5 |

旧行号元数据重算得到 3006 个排除页，与计划一致；计划页重叠为 0。旧留出正文不打印、不人工阅读、不用于 teacher 或造题；后续仅程序计算消息 hash/既有首 pair group，用于去重。未修改任何旧文件或计划。

首 20 页：2026-12-03T23:54:44+08:00 至 23:54:56+08:00，约 11.1 秒，20/20 成功，2000 行。继续执行同一 200 页计划，前 20 页仅本地核验；第二次运行 23:57:16 至 **23:58:16**，新增 56 页成功，124 页各两次 HTTP 429。总计 **76/200 页、7600/20000 行**，全部 76 成功页版本和完整性校验通过。没有重复成功 HTTP 页；没有增加第三次尝试。

429 实际发生区间 23:57:45 至 23:58:16。248 个失败响应均来自 CloudFront，HTML 明确写 `We had to rate limit you`。全量响应头检查**没有 Retry-After，也没有 RateLimit/Reset 类字段**。因此不能声称服务端给出了明确恢复时间。错误 body/headers 与每次时间均已归档；之后未发新网络请求。若恢复，应由 root 新建延迟/速率策略并只取原计划缺页，保留本阶段错误证据，不覆盖 manifest，不绕过限流。本 partial 是实际成功子集，不能称完整随机 20k 或外推全库合格率。

原始 HTTP 证据：`data/course-expansion-sources-v1/belle-viewer-snapshot-v1/http-snapshot/pages/<offset>/attempt-*.{body,headers.json,headers.txt,meta.json}`。两次运行报告在 `http-snapshot/runs/*/report.json`，reference 记录主仓库旧源绝对路径与固定代码 SHA。

## 阶段二：partial inventory 与初筛

新增 `scripts/prepare_belle_snapshot_candidates.py`，SHA256 `9aeeb4fcfbdfae3355e40b8e6fa5216c00433b1f0340c6fc82a128c44e9ae69c`。不联网、不调用模型；重新验证所有 324 个响应尝试的文件 SHA，以及 76 个成功页内容。输出新目录 `data/course-expansion-sources-v1/belle-viewer-snapshot-v1/partial76-initial-scan-v2/`：

| 文件 | SHA256 |
| --- | --- |
| source-manifest.json | d7e2bf522ea0f864f40fb1c66e26b169a416ba98f6e96534224a7f5a0c8a5129 |
| records.source.jsonl | 1b67735a8bfc39481bb04de50f18f50f9e7002fbf49a0f4fb111070cddbdc3cb |
| row-inventory.jsonl | 06bc943b10c1d1e92114b044aa7a1f68f1543a27efb184f5eb5cbecddc75234a |
| http-attempts.jsonl | 3ee71e7f61ebf0f7e90da942d414329c1575c34e0da66eea2684a285e7b4508b |
| rate-limit-evidence.jsonl | 81d1bf78aebd2367c46e3c43edc70453eb75f03ddc20ba377e28751c76ffe8f8 |
| candidate-manifest.json | 52da43dc03e55a9215abb6f689714a50c28371d6edab2641aec49a8a95882f64 |
| candidates.all-scopes.jsonl | 3d4a2fee78c68fd6af78ee12f7899b40d8cd0fd24ffb90b573a9a0e015f3889f |
| dialogue_review.candidate.jsonl | be5df3263c86e3ffaeed3877bbd4e277e554d7b404e7d8a4f8551274bf68c7a1 |
| prospective-vocabulary.json | c754fe0c8291739484155221158324f08d23afc54eec64266465766aade29bc4 |

`source-manifest.json` 含全部 124 缺页 offset；每行保 source row 索引、原 row SHA、page offset。`scan.jsonl` 是全部 7600 行的机器结构/编码/分类记录，13 行角色解析不合法被隔离；源 raw 完全保留，不猜角色、不补对话。所有原 7600 行的六标签和 640 名字检查均零命中，另有 `raw-marker-name-audit.json`。

绑定学生原 vocab `out/units-contract-20m-20261203/reference/run1-vocab.json` SHA256 `07bf6fe8ca7f61f8e84f5ba7531eda053a879194fc7ee6cfa2dce1fe8bea31ab`（utf-8-sig 读取，不改 BOM bytes），原 persona SHA256 `14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51`。以原 4159 个字符 ID 不动、候选实际消息和固定 persona/问答边界追加 347 字符，构造 **prospective** 2048 编码；不声称正式最终 joint vocab 已冻结或迁移完成。

初筛移除标签、held-name、成人专业 topic、外部实时操作、明显 assistant 身份冲突、乱码/markup、长重复回答、无儿童主题及超长等候选。这里的“移除”是排除整条，不静默改内容。分类只写 metadata：

| 候选类型 | 行数 | 语义内容字符 |
| --- | ---: | ---: |
| dialogue_review | 2988 | 1027055 |
| knowledge_review | 242 | 95428 |
| math_review | 57 | 20633 |
| 合计 | 3287 | 1143116 |

候选监督 token（assistant 内容+newline+最终 EOS）合计 1011450；最长 1207 输入 token。2/3/4/5/6/7/8 轮分别 **1904/755/383/157/63/19/6**；没有机械 2–4 轮上限。2425 条至少一消息超过旧 100 字，1908 条总内容超过旧 300 字。用户 `我叫`/家庭事实等状态对话 4 条保留；不是用固定 persona 取代用户姓名。无运行时标签或题型路由。

28 条与历史首 pair group 或整段消息 hash 相同的行被排除，说明排除历史页不能替代对话去重。剩余 3287 行对应 3283 个首 pair group，其中 4 组各 2 条；`candidate-diagnostics.json` 列行号/ID，**不能声称 3287 个独立场景**，也不能宣称已去除所有近重复。今后正式选入需按 conversation group/fact 与原文 exposure 另计。

1546 条原消息含换行（对话 1440、知识 87、数学 19）。每条 `original_messages` 原文保留；`messages` 仅显式派生为换行段替换一个空格，逐消息写 before/after SHA 与 `requires_semantic_layout_review=true`。换行列表、诗文、表格可能有语义或结构依赖，**不能自动认定这种派生已内容等价或格式通过**，未审核不得入正式训练。结构化 JSON 和未知 `【重点】` 不删改。

机器 topic/知识/数学 regex 分类不是语义鉴定，仍可能错分或漏掉事实题、成人内容、身份错位、模板/拒答。自然追问词与合法角色也不能证明答案真正依赖前文。全部候选必须全文复核题意、年龄、事实、用户/assistant 角色、信息更新/指代/跨轮保持及信息不足目标，再进入正式清单。没有创建 teacher jobs、默认通过或训练配额承诺。保留 GPL-3.0 及 upstream research-only 限定，deployment=false。

第一次 partial 初筛启动发现 metadata 合并重复传入 `offset`，在解析响应 metadata 时失败，尚未写 source manifest/candidates；原空 `partial76-initial-scan-v1` 留作失败身份未覆盖。修正后新增端到端 partial+429+篡改测试，并使用新 `v2` 目录。v2 开始 2026-12-04T00:02:01+08:00，结束 00:02:11+08:00。

## 核验与可复现命令

新增 `scripts/test_freeze_belle_viewer.py` 两项测试覆盖 revision/partial/行数/顺序/截断拒绝、超时一次重试、已有页不重抓与 partial 不冒充完整；新增 `scripts/test_prepare_belle_snapshot_candidates.py` 四项测试覆盖真实 parser/用户状态、后轮及 assistant 标签/held-name、长消息/JSON/未知标题保留、显式换行派生，以及 partial HTTP 证据、429 reset header、去重和证据篡改拒绝。均已实际通过，不是模型评测。

新增可选 `internal/data/belle_snapshot_codec_test.go`，在显式环境变量下调用 **真实 Go `data.EncodeDialog` 与字符 tokenizer**，逐 3287 条比对 Python 生成的完整 token IDs 和 mask SHA、监督数/context，并检查实际 decode 无六标签。实际全量通过。默认常规测试不读取此源；没有模型 forward 或能力测试。

```powershell
python -m unittest discover -s scripts -p test_freeze_belle_viewer.py -v
python -m unittest discover -s scripts -p test_prepare_belle_snapshot_candidates.py -v
$env:TINYGPT_BELLE_CANDIDATE_DIR=(Resolve-Path data/course-expansion-sources-v1/belle-viewer-snapshot-v1/partial76-initial-scan-v2).Path
$env:TINYGPT_BELLE_PERSONA=(Resolve-Path out/units-contract-20m-20261203/reference/persona.json).Path
C:/Users/zx187/go/go1.27.2/bin/go.exe test ./internal/data -run TestBelleSnapshotCandidateActualGoCodec -count=1 -v
C:/Users/zx187/go/go1.27.2/bin/go.exe build ./...
C:/Users/zx187/go/go1.27.2/bin/go.exe vet ./...
C:/Users/zx187/go/go1.27.2/bin/go.exe test ./...
```

以上 Go build/vet/test 均通过。固定验证产物 `out/balanced-course-training-20261203/belle-page-snapshot-validation-v1/` 含各日志、完整命令/退出码、`source-sha256.json` 和完成时间 `validation.meta.json`，明确 `NOT_A_MODEL_EVAL`。实际源码 SHA 与 source/candidate manifest 绑定一致。生产源、历史留出、冻结教师 worker/snapshot、已发布权重均未改。

结论：已恢复一个可核验的官方 **7600 行部分来源**与 3287 条待审候选；原计划因限流未完成，完整 20k 来源尚未得到。编码实现测试通过不等于小学生综合能力、自然多轮内容或模型历史利用通过；没有新学生能力结论。
