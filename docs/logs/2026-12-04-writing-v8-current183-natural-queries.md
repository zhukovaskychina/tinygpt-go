# v8当前183正文的单自然问题候选

日期：2026-12-04。问题：机械合并时v8当前183父仍为body-only，缺可供题文独审的自然学生问题。任务只对新蒸馏v8补Q，不重开旧1939校字/内容审；全部CPU、本地文件，没有GPU、teacher任务、训练或部署。状态：前92已冻结候选，后91继续；新Q均未由作者自批。

## 当前版本与源合同

唯一正文源为 `data/balanced-writing-v1/body-batch-v8/current-body-reviewed183-index-v1/parents.actual183.body-version-index.jsonl`，SHA `2c01f97709cce72550d3630382357e4a8529fbdf29c3775815a57d43eb52c8d3`。该目录无README，已读实际manifest、版本日志 `2026-12-04-writing-v8-current183-body-version-index.md` 和既有native24自然Q说明，但不拿旧stopped raw替代当前版本。

沿用户/主任务已明确的一父一Q、保正文、非作者独审方案，按brainstorming技能的信息已明确直接执行分支，不重开设计审批。逐篇读当前raw_body、source card/目标/原题/grade/scope后拟自然题，不把原卡所有细节转成正文没兑现的题面，不因已有正文批准就自批Q。原始思考、teacher EOS、编辑稿与teacher原稿身份保分离。

## 前92：实际全文阅读与Q作者决定

原索引位置1–92的92篇当前正文及源卡已逐篇完整读。每父写1条无标签自然问题，G4/G5/G6=32/30/30；没有通过更改正文才能拟题的hold，**不等于92题题文已通过**。正文零改、新父0、问题独审批准0。

作者逐篇决定与正文逐字证据在 `body-batch-v8/natural-query183-current-candidate-v1/author-parts/part001-016.json` 等11份分段文件。具体收窄：0006原题“忘记”，当前只明确词义不确定/查词典，Q用“不确定”；0083误借的是小诗，不照原卡小故事；0085电量只剩一点，不写用尽；0092小杰自己卷画取走，不写我亲手交回；0099只提出下次连路线，不写已完整试走新路线。阅读室按当前空间/声景scope拟写景题，不强加未给完整诗篇的读后感。写景的拟人/比喻、写人里的普通省略不重新设安全/伦理/物理门。

冻结候选 `data/balanced-writing-v1/body-batch-v8/natural-query183-current-candidate-v1/first92-frozen-v1/questions.actual.candidate.jsonl` SHA `af86a0691763e6ee542d6474a808277e11fdbf2431313f988b478a76c48c68f8`，92行。含完整当前raw_body、原题/源卡/job与hash、grade/scope、selected artifact/精确既有全文批准、Q/querySHA、正文quote offset、题面差异说明与teacher停止来源；所有 `question_semantic_review_pass=false`、`independent_query_body_review_required=true`、`training_ready=false`、`deployment=false`。作者可能也是部分前版正文编辑者，披露身份，不能自批新Q；既有正文批准只按准确既有收据继承。

## EOS与raw/平展身份

每行保实际生成来源的finish_reason=eos。Qwen3 native以explicit-final记录绑定原raw SHA和提取说明，不猜旧模型token ID；有观测ID的Qwen3.5原raw引用保留其实际字段。原thought/EOS不进入正文。若当前是编辑稿，明确selected body SHA与original teacher final SHA是否不同，不宣称teacher原稿已完全合格。

历史flat、raw及“仅去换行”的诊断SHA分别保留，特别原8B额外删空白的历史差异没有被静默统一。本任务不构造最终messages、不选Go平展adapter，不称Go编码/学生EOS通过。

## 机械验证

`scripts/prepare_writing_v8_current_natural_queries.py 1 92 .../first92-frozen-v1` 于2026-12-04T05:17:17+08:00实际完成；先核current索引SHA、源job规范SHA、selected artifact/approval精确文件行/canonical rowSHA/current rawSHA、quote与源EOS身份再落新目录，拒绝覆盖。

另实际运行 `scripts/verify_writing_v8_current_queries.py .../first92-frozen-v1` 做独立磁盘回读：源文件SHA、92当前原文逐字不变、grade/scope、问题与证据offset、历史flat三种SHA、正文和Q六标签/CR以及640名字0、问题LF/替代字符0、新Q批准false逐项通过。它只验证机械身份，不能代替root/comp非Q作者的逐篇题文独审。

下一步：root/comp可立即读取前92全原文/Q候选并独审；本代理继续后91，不等待审批才推进，也不计新增作品。

## 后91完成与全183覆盖

原索引93–183的91篇current raw正文和source card/目标/原题/grade/scope已逐篇完整读，后91每父1自然Q，G4/5/6=33/30/28。冻结 `natural-query183-current-candidate-v1/last91-frozen-v1/questions.actual.candidate.jsonl` SHA `541e12ec2b9922b48af5b2a1a9b80783ba55f94a8b2d6eea57e1ad1a171089e3`，完成2026-12-04T05:28:00+08:00；独立机械回读47源文件于05:28:01+08:00通过，manifest SHA `279d5eb85933ddee87cb2b3a6d28463c6af70a5978898bc11483aecf884590d9`。hold0只说明可拟题，不是作者批准题文。原文/Q没有为纠错相互重写；118证据初稿误多一个我字被字面断言拦截，正式输出前另存 `corrections.literal-quotes-v2.json` 显式修证据，旧作者分段未覆盖，正文和Q均没改。

后批例：0111观看原创虚构老电影的Q提供实际影片梗概（孩子找小狗、先披外衣）；0119按同桌提醒/绿萝新叶，不沿卡写老师召集/花开；0131按当前共同编一篇原创蜗牛故事，不要求各自已有一篇；0153是先问意愿后不录，不虚称留下音频文件；0199题面明确虚构家庭出游照的文字创作，不当对未给图片的识图；0198保G6读者而不把叙述者改成六年级，也不新增勺子材料规则。全部Q为一个短自然请求，正文未整体塞用户prompt，没有无来源书/诗鉴赏任务。

root已对前92新增问题、genre/scope/card/字面证据/原题差异逐项读审，92A/0Q改。收据 `first92-root-new-query-review-v1/reviews.actual92.new-query.jsonl` 实算SHA `f8499debe16f622c8b505adc4654b5f016d9ef7091622f3c64b91b8d92733c06`。root没有重新全文读92未改正文，而是逐项核准确raw/source/既有非编辑者全文批准继承，并披露可能是prior body editor，不当新增全文自批。此收据与新Q+bodySHA精确绑定；前92原作者候选仍false，不覆写冻结文件。

新 `authored183-coverage-snapshot-v1/parents.actual183.question-version-index.jsonl` 按1–183完整顺序列同父/当前bodySHA/单QSHA/来源行/新Q审状态，183父零重复、183问SHA唯一，body编辑0、新父0；快照时前92新Q非作者通过、后91新Q待审。总G4/G5/G6=65/60/58与原183一致，raw正文87,731字符原样保留。不存在把补Q计作183新作品的口径。

此任务候选补齐已完成，后91交root非Q作者复核；最终adapter/codec/学生停止/全局近重拆分与曝光仍false，无GPU/teacher/训练/部署，旧1939仍按用户format-only保留未动。随后依root另派范围转首100基础知识分层筛选，不并发启动教师。
