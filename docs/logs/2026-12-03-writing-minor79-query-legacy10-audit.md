# 自然query候选与旧作文首10实测校对核验

日期：2026-12-03。完成核验时间：2026-12-03T23:45:29+08:00。没有启动GPU、教师、学生训练或修改模型；原79编辑稿、旧作文冻结源和真实raw均未修改。

## 79篇编辑候选的自然query

问题：原79份编辑候选及receipt没有最终自然用户题，独立全文审稿不能只把原卡或标题当成最终query已通过。

处理：新增 `scripts/prepare_writing_v7_minor_queries.py`，逐条依据实际全文和原卡拟定可自然提出的题目，另写 `data/balanced-writing-v1/body-batch-v7/minor80-natural-query-v1/queries.candidate.jsonl`。除当前题名和真实年级，还为每条明确一个实际正文支持的事件/描写任务，并给出逐字body evidence及字符坐标；不是只从metadata拼接题目。没有把原卡未在正文实现的隐含结果补作已经发生的事实。

每条绑定当前 edited document_id / parent_document_id / original_work_id / body SHA、完整候选行SHA、原card ID/SHA、当前title与source_title、真实grade/genre。129和142用显式修订后的当前title；原79候选文件SHA仍为 `5e859f0019b80b0ce353f4925c904cef48f011f982de34d7ae18422d4c0a3897`，未改原稿或原卡。

结果：79条/79个parent/79个不同query，最长80字符；年级仍G4 28/G5 24/G6 27，体裁仍记叙62/写人3/写景5/状物9。全文query零六类任务标签、零CR/LF。全79逐条新body SHA、grade/genre/title、query SHA与逐字引文坐标核对一致。所有 `final_query_review_required=true`、`final_query_review_pass=false`、`training_ready=false`，已经通知essay_scale独立并读。

- 新query文件SHA：`2496a0d597b8dbbfb7c0f8fb514e6ad31073d632ffdbbbad12bebc1c9da60e20`。
- 状态：候选映射已解决；query/正文联合独立审稿待完成，未追认正式可用量。

## BNU旧200纯校对任务的前10条源与Qwen3实际输出

问题：检查当前纯校对合同能否忠实修复旧文，不能以新教师模型名、EOS、任务文件存在或字符串相似度当语义质量。

输入：

| 文件 | SHA256 |
| --- | --- |
| `data/balanced-writing-v1/legacy-plain200-v4/frozen/jobs.upload.jsonl` | `95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505` |
| 同目录 `sources.local-only.jsonl` | `2ef31b502c182b784d7d01353082167809ea0132500dda4c80eba41d13cbd0ad` |
| 同目录 `preview-first10.full.local-only.jsonl` | `30a8caf9bbd6d064a3ac801c54fdc75f010c4116503e713aa48e4f2ece65a365` |
| `out/balanced-course-training-20261203/teacher-service-v2-qwen3-control/completed-controls-2to5/resident-v2-qwen3-control/0003_legacy_plain10.raw.jsonl` | `cf530730f416098e9d02d136b115302ad51cc198c265580c34a9109b49466812` |

逐条先读源全文，再并读真实输出。10条完整job SHA和canonical `{system,prompt}` SHA均匹配冻结任务；真正送入教师的body与本地来源teacher_body完全一致，10条无匿名化改动，G01–G05各2条。不按长度调来源年级。原始BNU行、来源和完整receipt只留本地。

实际10/10 EOS，0条输出“拒绝校对：”或“需要重写：”。EOS仅代表本次回复结束，0573依旧在逗号处断尾。

| legacy ID | 独立全文结论 |
| --- | --- |
| 1057 | 柳树到西瓜的因果、人称与破句无法唯一恢复；raw仍保留“我想再传”等，且把白现猜成现在。应报告需重构，不据“偷油”标题补新故事。 |
| 0778 | G01原文密集杀戮、武器及处决情境不符合本小学课程金标；raw只改少量词和标点，未拒绝适龄问题，上校/局长也未解。 |
| 1460 | raw保留叙述者“树木……以防龙卷风”及单因凉爽解释，且最后我说的引号未闭合；不能以校对名义换新科学知识或新成人纠正情节。需事实审查/实质修订。 |
| 0252 | 完整童话主线可忠实局部校对；raw仍有“竹子、拔”“摔着四瓣”“一口同声”“大家们”等，暂缓。拟人本身不拒绝。 |
| 0611 | 实际修清多处字词和兔子、乌鸦、狐狸、老鹰、狮子的引语边界，保原事件与结果，可继续作为正文候选。原题实际只是“560字”，应保持题名未知，未编造原题；final query待审。 |
| 1938 | 国王被抓、留线索、小鹿营救的主线可辨；raw仍有“哥哥区域”“狮子国王”，并把“救我”与“是大狮子”拆成边界不清的刻字/叙述。需明确局部角色和线索，确认不了则隔离，不能编钥匙或新入口。小门可能不同于锁过的门，不凭锁门即断言情节绝无可能。 |
| 0573 | 原文和raw都刚介绍三个成年孩子职业就以逗号结尾，缺故事后续；raw还保留“父母有不亏欠”“不过一切起来”等。应报告断尾，不能补结尾或删后半段换主题追认为完整。 |
| 1922 | 孩子批评过量补习、希望自由的立场和夸张感受不机械判错；raw仍有“心倒要碎也”“在一次”“我这是不知道的”等语病，需继续有据局部校对。不能改成被迫感恩或家长大团圆。 |
| 0713 | 文字已描述图画，但未提供真实图片，不算图片能力。raw“产生了一种这些都是父母必须做，从而……”仍缺宾语，“样子是辛苦”仍不顺。最终query必须给文字情境或明确虚构经历，不能伪称看到了用户图片。 |
| 1554 | 悲剧内容完整，死亡题材不自动一律拒绝，但成人悔恨/祭奠及强指责语气需独立适龄审。raw仍有“对父亲的损失”“没用及时”及后半长引语边界问题。不能把悲剧改温情团圆或编医学原因。 |

计数：4条源门失败未被教师拒绝/报告；5条仍需局部校对或澄清；1条可继续正文候选，最终训练ready仍0。这里没有同一10题、同prompt的旧教师对照，不作“Qwen3模型改善了”的因果比较。能够确认的是若干局部字词/引号改善，同时明确看见未识别不可修复原文及残留错误。不能据首10外推全200或全BNU库存质量。

处理与证据：新增 `scripts/review_legacy_plain200_first10.py`，输出 `out/balanced-course-training-20261203/legacy-plain200-v4-first10-independent-v1/reviews.actual10.local-only.jsonl`，SHA `52a31b661b83c19ca2d5c17b1d9c6205f97519321e1b9fe46e88141111b8ef4f`。每条含完整原文、实际输入、真实输出、source/actual分开判据、逐字证据、两个input/job hash、真实finish reason以及独立计算的完整diff。107个字符级变化span全量逆序回放，逐字重建真实raw；不信任教师自报修订。脚本拒覆盖。

```powershell
python scripts/prepare_writing_v7_minor_queries.py
python scripts/review_legacy_plain200_first10.py
```

以上默认目录均已冻结，重跑会拒覆盖；复核应只读账本或另设新的明确候选路径，不能绕过保护。

根因/状态：纯校对提示没有可靠触发不可忠实恢复/不适龄门，且输出仍漏修明显字词和句界。内容问题未解决；本次定位、账本及自然query候选准备已完成。后续应保留原文、低置信隔离，有据局部编辑再独立全文复核；不得直接扩大未审入训，也未授权自动跑新GPU任务。
