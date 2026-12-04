# 综合输出匿名内容审稿与测量完整性

日期：2026-12-03（Asia/Shanghai）。

## 问题与根因

旧chat exact把正确同义表达算错；旧essay长度/标点proxy不能判断题文、因果、人称、数字、重复和结尾。根任务将这些gate_score设null，要求对真实chat/essay/cot输出用预冻结量表内容审稿，并避免把审稿器失败又当成学生退化。

本项仅实现 `scripts/review_comprehensive_outputs.py`、测试与明确NOT_A_MODEL_EVAL假回执证据。不进行教师/学生推理、checkpoint加载、GPU操作或训练。

## 处理：prepare

- 输入真实六矩阵raw.jsonl、summary.json、persona和 `out/balanced-course-training-20261203/eval-contract-v2/content-rubric.json`，核对其冻结manifest SHA。正式要求chat/essay/cot各>=100个完整唯一case；小fixture必须显式 `--not-a-model-eval`，所有产物目的注明非模型评测。
- 每个真实assistant轮一个匿名job：包含用户、此前实际predictions构成的rolling历史（与generation_raw的strip-only一致）、原始本轮输出、观测stop/token/effective_limit、persona和完整冻结criteria。没有把旧gold assistant、checkpoint名/路径或源exact/proxy分数放进teacher job；private映射保留来源与全SHA。
- 不篡改模型原始输出。实际标签、空输出、被跳过的污染历史、长度cap独立记录；观测数组/停止字段/长度相矛盾是输入测量证据错误，不能假装有可靠结果。
- 程序为实际history/output逐句构造sentence_catalog，包含唯一ID、角色来源、原文字符offset与精确原句。教师只选ID和解释；程序回拷原句，避免Qwen逐字重写引文不可靠。原坏作文gold完全不参与质量判据；字数仅private诊断记录，不作门。
- job的system/prompt/metadata.input_sha256与现有teacher_course_worker兼容；全job另有完整job SHA，ID唯一。

## 处理：score与测量边界

- 核对冻结jobs/mapping/raw/summary/rubric/persona文件SHA、唯一case/job，以及每个teacher回执input_sha256+job_sha256。
- teacher必须由worker观测finish_reason=eos，completion_tokens未达max_new_tokens；教师自己在JSON里宣称停止不算证据。完整严格bool criteria、每项output句ID证据、至少一项实际history证据、false项issue及证据索引、accept/reject一致性全部必需。可选quote若与程序原句不同则无效。
- 正式审稿还需teacher run meta和固定Qwen2.5-7B-Instruct verified-model manifest：jobs/model/worker SHA、完整数量、完成时区时间、实际模型文件SHA目录清单匹配。不会读取或加载模型权重。
- 缺失、重复、错SHA、非EOS、坏JSON/缺字段/伪句ID等分别记录为unscorable/coverage不足，不给学生内容判0。只有有完整有效审稿的case计内容pass/fail；分母不偷偷缩小，整套coverage不足时content_pass_pct=null，另报仅scorable样本的诊断百分比。
- 模型自身empty、六标签、跳过污染历史、真实length_cap是确定contractfail；即便teacher误accept也不给strict pass。若teacher本身同时无效，内容仍是unknown，合同失败与测量失败分开。
- 按case所有实际轮合并content pass、strict pass、各criterion及coverage。chat允许同义，essay不依赖字数标点。cot和教师指出的数学/事实项列独立oracle待办；知识/math未交给此teacher充独立oracle。
- 所有teacher accept仍只是暂定意见。final_gate_score始终null、final_gate_ready=false，自动生成按capability×pass/fail/contractfail/unscorable分层的独立全文审查计划，要求阅读完整实际历史与全文。不得用选句或teacher accept替代独立全文复核/专家认证。

## 处理：compare

基线/候选必须同rubric SHA、persona SHA、user cases/index集合、评测代码/格式合同、teacher identity/worker SHA；不匹配直接拒比较。测量coverage不完整时退化/reject均null，不把未知学生表现判零。完整覆盖下使用精确Fraction比较百分点：下降恰5点不算超限，>5点拒交付但明确provisional，confirmed_model_regression=false，仍须judge小批校准与独立审查，不能只据teacher数字最终认定学生退化或可交付。

接口：

```powershell
python scripts/review_comprehensive_outputs.py prepare --raw RAW.jsonl --summary SUMMARY.json --rubric FROZEN/content-rubric.json --persona PERSONA.json --out NEW_PREPARATION
python scripts/review_comprehensive_outputs.py score --prepared NEW_PREPARATION --receipts TEACHER_RAW.jsonl --teacher-meta TEACHER_RAW.jsonl.meta.json --teacher-manifest verified-model.json --out NEW_SCORE
python scripts/review_comprehensive_outputs.py compare --baseline BASE_SCORE/report.json --candidate CANDIDATE_SCORE/report.json --out NEW_COMPARISON.json
```

prepare默认使用rubric同目录manifest.json；可显式--freeze-manifest。真实teacher执行由根任务独立授权/校准，本脚本不自行调用任何模型或外部服务。

## 证据

```powershell
python -m unittest discover -s scripts -p test_review_comprehensive_outputs.py
python -m py_compile scripts/review_comprehensive_outputs.py
python scripts/review_comprehensive_outputs.py --help
```

8项实质测试通过：实际rolling模型历史而非gold、checkpoint身份不进jobs、同义答案无exact惩罚、错双SHA/EOS/非bool/缺项/伪引文/缺issue、缺失和重复回执、坏JSON/坏嵌套结构均unscorable而非学生0、模型标签/empty/cap确定strict失败、formal缺teacher凭据不出分、同合同case门和5pp边界/coverage守卫。

假证据目录 `out/balanced-course-training-20261203/content-review-implementation-v1/`：完整及截断fake teacher回执、对应ledger/score/比较。summary明确NOT_A_MODEL_EVAL、teacher_inference_performed=false、student_checkpoint_loaded=false、gpu_used=false、torch_imported=false。截断教师回包对应chat内容分为null，known_content_fail_cases=0，final_gate_score=null；不是学生被判错。没有真实教师或学生评测结果。

| 文件 | SHA256 |
|---|---|
| review_comprehensive_outputs.py | 473fa27f78b1aa0208a79e140f3589dd247f177bda2f165031024e613cacc7b3 |
| test_review_comprehensive_outputs.py | fd71b95069ca640d92156741d268957438df78cc8227f5e63c3589fafe51b612 |

## 状态

实现与fake证据验证已完成。审稿器尚未通过真实小批校准；独立全文内容复核、独立数学/事实oracle和真实学生综合能力均未验收。只报告代码结论，不声称已有模型质量或退化结论；不部署、不改冻结评测源、不操作GPU。
