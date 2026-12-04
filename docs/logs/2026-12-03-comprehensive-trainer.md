# 综合训练器与追加词表迁移工具

日期：2026-12-03（Asia/Shanghai）

## 问题

已有单位训练器不能用于本次小学综合配方：该训练器含60%单位采样结构。新合同要求先作文/旧数据质量门，再固定十池综合日程；每正式选入行曝光1–2次，禁止源耗尽隐式循环；扩大词表/context时不能直接改配置后按新形状读取旧flat。

## 根因

本项为新合同实现。直接复用旧采样配方会改变学科份额；全token平均会使长答案改变权重；只改变vocab/context再load_flat会错读position、后续层和head。没有运行旧训练器来制造失败；新入口缺失由初始unittest导入失败确认。

## 处理

- 新增 `scripts/train_comprehensive_course.py`，不修改原训练器、Transformer数学或已发布权重。延迟import torch，plan-only可在本机无torch运行。
- 精确batch200配额依次为essay/dialogue/user_state/reading/knowledge/poetry/math/reasoning/tools/cot：40/24/20/24/24/12/24/16/8/8；batch只支持200整数倍。逐行监督token均值后除完整batch；microbatch只改变累积方式。
- 显式 `answer_spans=[{message_index,start,end}]` 指向assistant正文Unicode字符半开区间。禁止自动抽数字。默认aux_weight=.5；有span行目标为 `(CE+.5*answer_CE)/1.5`，无span行是CE。系数和固定为1；固定的是每池行/目标系数份额，并不保证实际数值loss或梯度占比。停止仅监测，不追加隐藏loss。
- 每池要求 `n <= steps*quota <= 2n`。共同可行步数为各池上下界交集；无交集拒绝。先完整独立打乱第一遍，再有限独立打乱第二遍的显式前缀；尾部与second_pass_rows写plan，绝不无限循环。
- 固定SHA及行数校验、全局唯一ID、严格Go EncodeDialog格式、CR/LF/空白/标签/OOV/context校验；assistant正文和其换行、末尾EOS受监督，user/persona/问答标签不监督。多轮按完整配对编码；每池记录真实轮数分布。结构合法不代表多轮内容已验收。
- manifest格式为 `pools:{POOL:{path,sha256,rows}},content_characters,gates_passed,replay_ratio,excluded_categories`，path相对manifest。正式训练必须实际正文字符>=40M且gates_passed=true、显式steps，并为D384/L9/H12/GELU/context>=2048。质量布尔门由协调任务审查证据后冻结，脚本不自行宣称已通过语义审查。
- 每池记录实际CE/aux/stopCE/stop正确/监督token/objective、累计行系数；另报实际objective loss份额和全局梯度范数，未测逐池梯度范数。逐行exposure.u8对应row-ids.json；source_document_id/original_work_id与fact_id/fact_scene分别聚合（缺字段退回rowID）。
- 固定progress.jsonl、每<=500步打印、显式save-every；SHA/开始结束停止时间、FP32和deployment=false写meta；中断保留停止权重。拒绝已有输出目录。正式权重mixed时间戳命名，单一权重线，无部署。
- 新增 `scripts/migrate_course_checkpoint.py`。先按旧shape拆token/position/body/head，再扩展拼接；旧词表顺序不变，新字符仅追加；旧token/position/body/head每个值原样保留；新增行用固定seed高斯初始化。Go head按 `[input][vocab]` 每行追加，不按新shape错读旧flat。GELU导出version4。拒绝已有文件及直接写生产out/*.json。
- 迁移可用 `--verify-torch` 对比旧token logits和FP32 flat转置roundtrip。新head类别改变softmax分母/候选集，不能保证旧概率/greedy不变。工具不修改tools/torch_gpt.py。

## 证据

本机验证命令：

```powershell
python -m py_compile scripts/train_comprehensive_course.py scripts/migrate_course_checkpoint.py
python -m unittest discover -s scripts -p test_train_comprehensive_course.py
python -m unittest discover -s scripts -p test_migrate_course_checkpoint.py
python scripts/train_comprehensive_course.py --help
python scripts/migrate_course_checkpoint.py --help
```

结果：训练器6项中4项通过、2项因未安装torch明确SKIP；迁移2项中1项通过、1项torch SKIP。纯Python测试验证精确配额、预算上下限、有限队列、Go消息/监督/EOS/显式span、真实CLI计划和未通过质量门拒训，以及head新stride/旧float精确保留/可重复seed。CLI测试使用临时合成200行，未使用真实训练数据或权重。

待在有torch环境运行的数值检查：独立logsumexp手算每行loss与logits梯度；不同padding长度microbatch下小GPT逐参数梯度；小模型迁移旧logits与Go flat布局roundtrip。测试不跑训练，测试小模型不是交付权重。

`go build ./...`、`go vet ./...`、`go test ./...` 均已尝试，当前shell PATH没有go，全部以command-not-found退出。常见安装目录亦未发现，需协调任务使用实际Go路径补跑。本项没有改变Go代码。

当前脚本SHA256：

| 文件 | SHA256 |
|---|---|
| train_comprehensive_course.py | b122b56afd9fe71dae3cb7acc1e4270dd0f252c5073624feb3eb8fc7f9aced3b |
| migrate_course_checkpoint.py | 5b5056491852a2f50d2511b07e6179c1624df9e5522be75e889744938ce49a9e |
| test_train_comprehensive_course.py | fb5f8f9de2eb836d4cc50a94934e9e39c2fea35d080b916414a434e3512c2e82 |
| test_migrate_course_checkpoint.py | 544273bdf6576ee7312548d83cdd52d8b89d3345f2ba1fbea34899170ff2db9b |

## 状态

部分解决：新入口及纯Python合同检查通过；真实torch数值/Go/PyTorch推理一致性、正式manifest计划与语义质量门待协调集成验证。没有启动训练，没有迁移真实20M权重，没有GPU重任务/部署/提交。训练数据行数、batch/steps/epoch/init/output与六能力前后矩阵均为未运行，不得把代码检查称作推理/小学综合能力通过。

## 阶段二：启动失败、生产路径与完整更新停止边界

根任务先在远端正确scripts/tools目录结构运行原8项测试，包含3项torch数值，全部通过，证据由根任务保存为 `trainer-numerical-tests-v2.log`。这是上阶段代码证据，不冒充本阶段修改后结果。

随后只读复核定位：torch导入/CUDA/模型/Adam初始化位于原try/finally之前。实际本机以缺torch调用train复现 `ModuleNotFoundError` 且 `run_meta_exists=False`；另SIGTERM直接抛KeyboardInterrupt，可落在优化器/曝光提交窗口，不能证明停止权重与ledger一致。根任务明确授权修复这些已定位问题。

处理：

- train在导入torch前落 `started_at/status=starting`；导入/CUDA/模型/优化器及导出失败均记failed、stopped_at、异常类型，并统一打印含时区finished_at/status。成功导出完毕才标finished，停止标stopped。迁移同样启动前写meta，失败留档；权重写partial后原子落正式名。
- trainer新增明确repo/out根拒绝（不依赖该目录恰已存在），并继续拒绝任何已有输出/旧生产目录；migration原有直接out/*.json禁写保持。布尔门严格使用 `is True`，数字1/字符串true等拒绝。
- SIGTERM/SIGINT只置停止请求，完整optimizer.step与step/exposure/stats提交完成后才停；不再在信号回调直接抛异常。新更新开始前已有请求则不启动。
- 对库内部主动抛的KeyboardInterrupt/异常，更新阶段标backward/optimizer/commit；optimizer/commit未完成者 `unsafe_partial_update=true`，不导出当前权重，只指向最近完整检查点。初始可用版本为冻结init；meta明确committed steps与checkpoint_steps，不能把较旧快照称当前步。
- 各保存检查点有独立 `*.ledger/` 曝光快照及权重sidecar；后续累计账本不覆盖旧快照。停止安全边界才导出stopped权重，权重/step/曝光一致。不改变模型数学、loss和优化器设置。

本机修改后：trainer11项，7项通过/4项torch SKIP；migration3项，2项通过/1项torch SKIP；py_compile通过。新增实质检查含导入失败真实meta、生产路径/非布尔门、优化器内请求停止完整提交、库内中断标unsafe；远端待补真实小GPT CPU更新中断时step=1/曝光200/检查点ledger一致，以及CUDA/模型/Adam三初始化失败meta。没有启动正式训练或GPU任务，根任务拥有远端验证和训练权限。

本阶段新SHA（上方初始SHA只适用于阶段一）：

| 文件 | SHA256 |
|---|---|
| train_comprehensive_course.py | 5448f7800a46df30af452905ca62138ae696aa03e5988853c615167407839b66 |
| migrate_course_checkpoint.py | 09ca29b3d22b79b2e6eacaa24c4fd4420a4ba88226073410253f67aa7a50f95d |
| test_train_comprehensive_course.py | 6907d32fa13bb5cea76bd7f4fac397ad47a481dc74fc160a3d8bb59e829a0557 |
| test_migrate_course_checkpoint.py | f5490c0fcaf54ea01200b10c8dd36a34f6ca506c2f9c1cd6ae5d96d1aa0cdc89 |

本阶段状态：实现与本机可运行验证通过；新的torch用例待根任务远端复核。Go/PyTorch真实进程推理一致性、正式课程/语义门和模型能力仍未由本子任务验收。旧logits保持指原词表logit值在FP32容差内；新增head类别改变概率分母和greedy候选，不能保证旧概率/旧回答保持不变。
