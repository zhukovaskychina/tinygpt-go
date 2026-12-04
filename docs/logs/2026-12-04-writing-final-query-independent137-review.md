# 作文最终自然问法：第201–337父独立全文审核

日期：2026-12-04，北京时间。状态：本分区全文及来源核验完成；两处问法需新版本局部修正，一父正文需重新打开审核。没有改候选、正文、模型或教师源，没有 GPU 调用。

## 问题与审查合同

作文正文已有前轮独审，最终训练使用的自然问题仍需独立与实际正文对应，不能只凭标题、元数据或教师自评放行。作者 /root/essay_scale 没有自批；本次由 /root/legacy_review 审最后137父，前200由另一审稿代理负责，父ID零重叠。相同题目有多篇合理完成允许存在，不把开放作文的不同情节当事实冲突。

实际逐篇读取137全文、274问法，保真实年级/文种/scope/父。关注问法是否满足，是否引入不存在的先决事实、换人物/动作/地点、把计划说成完成、把文学想象当科学或真实原著事实。本文书部分只审内容对应，不认证称呼/署名/日期分行的正式格式。自然共情与比喻不按系统事实断言定错。发现正文新问题仍重新打开，不以旧批准作为免责。

## 冻结输入

目录 `data/balanced-writing-v1/final-query-authoring337-final-v2/`：

| 输入 | SHA256 |
|---|---|
| query-independent-review-201-250.input.jsonl | 3360f6e9922b5a6f82f734b1f576ed78bb4eabb9027f280df05710a299321d48 |
| query-independent-review-251-300.input.jsonl | f4d2e06a750420bfe136b4ad9a4964c35c27908a9ef5194c05c5d5961c577676 |
| query-independent-review-301-337.input.jsonl | 6746027fd2e9e410c6c8c73e15d173cd35d56ce1d5f8b98f1c6b8c6c42b12cf5 |
| manifest.json | 70c00b5c27dab74840d34d27cc7ad62dd91ce911bb3a88093a4f41717bd15056 |

收据脚本逐父核对：实际输入文件SHA、canonical source_full_input SHA及原plan中对应行、source body 文件与canonical行SHA、source body review文件/行SHA、v1候选文件/行SHA、真实正文SHA、每个querySHA、作者quote字面及坐标。不会从标题猜正文。

最初收据脚本把 parent 等同 edited document_id，检查203时拒绝；实际 parent 是 original_work_id，保持两种身份后继续。222等原来源是教师 raw_text，非 body 字段，脚本拒绝后明确核实只有非空段行strip并拼接的既有单段派生，逐字无其他修改；收据同时保原始文本SHA、最终bodySHA和具体转换。没有为通过检查静默改源。

## 结果

| 口径 | 通过 | 待局部修正 |
|---|---:|---:|
| open_title | 136 | 1 |
| grounded_context | 136 | 1 |
| 合计variant | 272 | 2 |

135父两个问法均对应；另265及324各有一个问题。**问法通过不等于正文全部重新通过或训练ready**，全部收据 training_ready=false；324正文需复审，不能因其grounded问法可满足而放行整父。337个父的最终训练选择/计数仍由主任务冻结，不能把两问法算两篇独立作品。

### 265：grounded地点歧义

父 `body-v7-plain-0066`，原query：“写一篇春游收尾的小事，写我在垃圾袋中留下集体画作，再按现场标识分类处理其他物品。”

正文逐字：“我先小心翼翼地将几张画纸拿出来”；随后平铺草地准备保存，最后“将那几张集体画纸卷起来，放进书包里”。“在垃圾袋中留下”易理解为仍留在袋内。原正文不改；建议主任务独审后新版本query精确替换为：

> 写一篇春游收尾的小事，写我从垃圾袋中取出并保留集体画作，再按现场标识分类处理其他物品。

open_title《春游后的垃圾袋》可满足。

### 324：open_title中心动作未明确出现，正文建议与后续动作衔接待审

父 `body-v7-plain-0177`。开放题为《把作品留下来的美术老师》的写人作文；正文确有指出颜色优点和鼓励探索，未明确叙述老师把作品留下来的动作，标题不能替正文补事实。建议新版本题为《鼓励我再试的美术老师》，但不在本轮改候选。

另有正文逐字对照：

> 你可以在这张纸上继续尝试，看看能不能让这处颜色更加生动。

> 按照老师的建议，在另一张纸上重新尝试

同纸继续与按建议另纸重试的衔接不一致。是否应该先另纸试色再返回原作，须主任务结合原卡/作者复核；本轮不能编写没有的步骤去使它自洽。grounded只要求老师指出一处颜色优点、鼓励再尝试，本身有正文依据，仍给query pass，同时明确body_re_review_required=true。独立发现不是对旧审稿统计的静默回写。

### 非错误口径与限制

315/318的grounded已明确“虚构阅读经历/虚构读书会”，优先该版本；open_title是可虚构的叙事作文请求，本轮没有把书名/角色故事认证为真实原著资料。阅读作文中未具名原创描写、人物的联想和幻想故事允许存在；334等G1幻想故事的拟人/时间压缩不作为桃树栽培或动物食性知识课。

未从专业体育或其他未核实领域扩写确定事实；本次没有以query审查替代全137正文的重新专家事实审稿。324新发现已单列完整正文和逐字证据。

## 新收据与复核

独占新目录：`data/balanced-writing-v1/final-query-independent-201-337-legacy-v1/`，完成时间00:49:57+08:00。每父有完整body、两query原文/SHA、原始输入/源行SHA、grade/genre/scope、字面证据和逐篇理由；每variant有独立结论和待修建议。人工notes按50/50/37分批保留，收据脚本只核验与打包已有逐篇结论，未用自动规则代替语义审稿。

| 文件 | SHA256 |
|---|---|
| parents.actual137.reviews.jsonl | ffb1ca915a707a6ba63dbcd2baa03c165e1c3c4a52768126a1af5674cd10c216 |
| variants.actual274.reviews.jsonl | e5f2827e39bb39cc9311020417b39a961d595f828a6271110fe5a2b54c6d3aba |
| body-new-findings.actual1.jsonl | e420826acc6f337335f5aa6d66b7bb3108d33294508f68f85981f144e2757d15 |
| reviews-201-250.jsonl | 5a0ef89d1319c1b1dd2277a79c5198c8fc9b07b8410962d243b08beeb381c9cf |
| reviews-251-300.jsonl | 2bf1f376a5a9ab9a19a9b1a7edf9f9997974fdc7b9daa351a7f7708bfcf4fd56 |
| reviews-301-337.jsonl | 3eff1a63d7a1c679d4d22e78884e8f0b82073cdfdb051a54b18effe3efb26606 |
| source-sha-verification.jsonl | bf0bce3c9c7d851a3c21642ce91fec3464f817a4defabbc6cf1800d7e14c8383 |

summary.json包含分variant/grade/scope统计。final-readonly-verification.json核对作者冻结outputs全仍同SHA，所有引用源/receipt输出同SHA，前200父零重叠，当前274query六类任务标签零命中。执行为CPU只读SHA/结构断言与新receipt输出，没有改运行代码，因此不重复运行与本次纯语料审查无关的Go测试。

下一步：主任务独审两处query建议与324正文新发现，必要时另建新修正版并保before/after SHA/diff；不要覆盖本次候选或原审稿记录，不把本代理建议当已批准修正。
