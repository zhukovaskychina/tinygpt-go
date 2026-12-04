# 现有库存补足内容预算

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户授权将距离4000万内容门尚缺的约2160万补入，随后追问语料能否保证六能力。明确答复不能保证，仍继续完成本次数据整合。
- 根因：前一批137340行仅18,397,016有效内容字符，是完成的新蒸馏与小规模覆盖视图，未绑定既有大库。已有数学/推理各600k、状态150k及小知识库，足够分层补选，无需继续GPU蒸馏。
- 处理：新目录`out/course-budget-fill-20261204-v1/`。先校验profile文件SHA和真实源SHA；基线按来源父关闭dev/isolation/held-name排除；数学按category/format随机分层180000；推理以整场景三题选40000组/120000行；状态按13族和轮次档选70000；合并字词11052、科学5361、适读阅读42。种子20261204，原库和已发布权重不修改，不使用通用成人阅读源凑数。
- 原始源：math SHA3b2e62daa0742c0bbb4401565daa9dc7a54ce7e437b9562c54063758fb255cf7；reason SHA b382bbab27a0f9e77ac973f61f058d45bb36609aef3cc76c71b70b40ce8b004f；state SHA0a3877ef7da445f0c74f2448f574d570cc4f3217798b58345e8a9d91ffb0e06a。小源与所有选集SHA见selection-report.json、sources.expanded.json。
- 答案与完整组：数学/推理逐行使用既有独立实际题文oracle重算；状态逐行用独立自然历史重放oracle校验。推理三答案各40000，保持所有40000整组而非只取易题。为新数学/推理/记忆及字词知识显式绑定合法答案span，不改变原训练损失实现。
- 对齐：补选math category TV=0.00000667、mode TV=0.01935；reason category TV=0.00170、mode TV=0.005045，均相对完整train来源且<0.05；完整原库validation/alignment/rule-evidence门通过、shortcut_issues空，冻结报告SHA另记。未读取封存问题文字，完整新联合评测对齐尚未冻结，不把这些源级指标说成全任务评测通过。
- 隔离：基线69来源组/96行排除（已知开发/隔离来源及留出姓名，关联阅读等同父一起排除）；state扫描2641条命中held640未选入。完成后实际导出523699行逐行复核，模型可见文本held640=0、被隔离父回流0、所有导出SHA匹配。隔离行和组原因分别在excluded-rows.jsonl、blocked-parent-groups.json。
- 格式/性能：全部走共享tinygpt-course-row-v1。为大库给normalize_text增加无标签/无换行的快速路径，和修改前冻结版本1000条随机Unicode/标签/CRLF/Tab输入逐字段结果完全一致；5项接口测试通过。当前adapter SHA830334b4fbb76990339a92e4f4ab27c6b4f3ad667bc9050f7deaa3f44c40647e；原冻结导出不改。
- 最终数量：统一523699行，精确重复0、格式拒绝0。有效内容46,078,705字符，相比18,397,016净加27,681,689。工具schema、结果、transport和metadata不计预算。来源/事实复用另列，不能说4608万独立知识。
- 目标架构预算：仅从既有真实checkpoint读取D384/L9/H12/GELU/context1024配置作架构参照，不选择其权重为正式init。按本批快照5181字符、context2048投影20,706,816参数，最低max(40M,2P)=41,413,632，有余量4,665,073。预算报告器初次误glob到acceptance.json，未生成成功报告；改为显式checkpoint配置路径后成功。没有修改checkpoint或正式迁移。
- 实际训练读取：所有523699行由真实encode_dialog检查字符往返、词表追加且旧4159 ID不变、监督mask/答案位/轮次stop/最终EOS和context；真实trainer --plan-only exit0。最长实际输入1771，低于2048。25项CPU训练相关测试在2号机独立CPU-only快照通过，无skip/failure/error（14:58:51+08）；CPU fixture的微小更新测试不算20M学生训练。Go build ./...、go vet ./...、go test ./... 全exit0，多数Go测试缓存，非新推理能力成绩。
- 证据入口：budget-report.json、post-export-audit.json、training-reader-check/verification.json、training-reader-check/trainer-plan-only/frozen.json、cpu-check/report.json及checks.log；导出manifest SHA b7b215275a2ee84be87431b54619036266aa07b94c66e931c1a2d0939b4fe2f4。CPU payload SHA65cda3abbb00f518226f3c96b7188fd0fb59f126f2cdb3e45166325a6cd75aa8，远端验SHA通过。
- 状态：本次补量、统一导出、实际编码与读取、代码测试完成，数据预算满足。最终全局分区/正式初始化与词表/S/六能力基线尚未冻结；training_ready=false、deployment=false，未启动学生训练。回答“是否保证六能力”：不能；必须同一权重训练后按六能力前后矩阵与独立留出验收。阅读/知识仍较薄、旧cot未全量步骤认证的限制继续保留。
