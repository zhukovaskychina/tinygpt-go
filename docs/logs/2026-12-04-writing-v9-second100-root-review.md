# v9第二100后50实际正文校对

- 日期：2026-12-04（实际执行本地日期）
- 问题：新作文不能凭卡片/生成停止即入训，须逐篇审原文、题意与真实内容。
- 根因：角色/物品交接、过度精确或无根据技术断言、源任务覆盖、标点格式与负面指令回声混在一起。必须分别统计，不能把格式小修说成科学错误。
- 输入：101-200-full-review-input-v1/last50.full-review.input.jsonl SHA46ae17b1f9ed93422b02b5737c97720f1c68b14d9cfdded507024868e7dba3ef；原raw f772c906d8c91d4b4237e44498f1232c59669d45e5ea46e69efd27642fd9ca6d；job3e2fb573f465f310e99577e9143b8ad7b065015f4fd6e44e4739ee75239c00ae。
- 处理：root全文实读sequence151–200的完整卡与正文，未把抽检叫全审。前50由legacy独立审，无重叠。原文和冻结源不改，后50独审reviews.actual50.jsonl SHAfd7a9130fa87e1b39a341e7424c1ef35e4951d635b62df5dfd30d7e5f3096219。
- 原稿判定：10原候选/35待编辑/5隔离重写。35包含闭引号、措辞/源任务小项，不是35科学错。172叶脉、177观察范围、181倒序回忆、184卡片归属/同意、192触物游戏信息状态等隔离。
- 事实核验：172银杏被编成中央主脉与非二歧分叉教学。伊利诺伊大学植物学原站 https://woodyplantstutorial.nres.illinois.edu/venation/ven-dichotomous.html 明确银杏二歧、扇出；查阅2026-12-04。未断言异常变异绝不存在，但原文没有异常标本证据，不能以文学自由认证植物事实。eFloras页面通过web open未能打开，不拿失败请求当全文证据。
- 新35明确编辑：101-200-last50-root-editor-v2/edits.actual35.candidate.jsonl SHA74d331633fd193947baf6c0d2079fd502f6105a6ce374b4c6b02e48d7ca914a6。完整原/新/逐操作count/中间SHA保留，author=root，independent_review=false、training_ready=false、deployment=false，增量作品0。补了已给定的收拾/许可/履约动作，是显式合成编辑，不谎称原教师已写。
- 编辑执行v1在160重复引号替换时匹配顺序断言失败，没有写出candidate；保留空v1目录，不覆盖。修为包含开引号的精确片段，写新v2并成功生成35。输出存在保护保留，未绕过历史冻结。
- 验证：实际每篇source body SHA、逐操作目标出现次数断言；结果尚待另一作者全文复核。脚本属于实验留档，不修改Go生产内核；未做学生训练或模型能力评测。
- 状态：部分解决。35改稿待独审，5隔离；自然问答配对、单段编码、全局近重复/拆分/曝光仍未完成。不能因此宣称已满足6000合格作品或开训条件。


## 后续35独审与4局部澄清

legacy完整读35原/新/卡/ops，首版内容32A/3minor，198称谓另澄清综合31A+4followup；root新4v3（179板上方格、186同桌同伴、194调小不假定旋向、198小主人）完整非作者独审4A。最新31原+4v3共35同父，非39；原作者不自批。receipt35 4e79bbecd962c730ae909648fc5af04adbbab716690e6f84c63d1f67ad14f201，followup4 1549286994139fc351712613f612f87a053aea587070300df2cd07175cb1d533，所有72原ops及4后续全链SHA重放通过。源卡我/风铃草、小影问衣架等差异保留；ready仍false。

## 第二批当前93正文身份合并

新second100-body-content-reviewed93-v1/parents.actual93.content-reviewed.jsonl SHA463114c179c9f96080aac9004275041323a922f852be132984ae47f077ff0750，22原+26当前修订+10原+35当前修订，排除7父。每个精确正文SHA与独审收据绑定，帽子v4是同正文元数据diff更正。正文35698字符，分段适配后34976；当前问题/全局近重/拆分/Go编码/曝光仍未验，不是93已冻结独立合格作品，ready全部false。可复现脚本out/balanced-course-training-20261203/merge_v9_second100_reviewed_bodies.py。

## 第二批93自然配对冻结至当前版本

comp实际全文93配对89A/4minor，root仅改4 query；comp重读4全A收据e1ff4d2f68e82bcf3089ba8e6d4903887d52fd26e26f62baee95b2a8fea44e0c。新second100-natural-query93-reviewed-v3/pairs.actual93.content-and-query-reviewed.jsonl SHAb6dc39732e1b7f680a473d67be6f3ecf935d5a92462ae3247b0d2faf03ce9e34，严格full_actual_pair深等值及父/query/raw/derived SHA绑定，89+4不是97。93问题唯一且实际messages六标记零，正文未再改，仍全局分区/独立近重/Go编码/曝光未通过，formalready0。
