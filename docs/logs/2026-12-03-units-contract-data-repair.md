# 单位合同与训练数据修正

## 日期、问题、根因

2026-12-03，Asia/Shanghai。用户授权统一合同、修正数据、先在20M训练并提速。

旧课程方向和direct/trace耦合，题目没有明确输出模式；留出混合多种迁移且存在截断测量问题，不能用总exact作唯一学习证据。当前模型迁移失败的唯一机制根因未定位。

## 处理

独立工作区 D:/codex/worktrees/units-contract-20m/tinygpt-go，分支codex/units-contract-20m。新生成器、回放构建、训练器及评测器均为新文件；不修改旧数据或已发布权重。授权后的设计/计划位于docs/superpowers/{specs,plans}/2026-12-03-units-contract-20m*。

data/units-contract-v2：288000唯一问题、38160有向基础组合、19080无向基础事实；24既有单位对、双向、direct/trace各半，明确指令、唯一最终答案字段。6训练问法、0/1/2条异维度无关记录；所有行用旧单位表独立重算数值、单位、算式。v1审计发现数字面板仅7/17/27、组合可见逆向事实，已保留原文件并生成v2修正，未训练v1。

train-sample、dev.numeric、dev.combo、dev.wording、sealed.numeric各288行。numeric基数末位7、sealed末位8、训练排除这两类；数字域2–999按位数分层。combo预留无向pair+base、逆向同事实也不进入训练。wording刻意共享已见事实，仅问法OOD。封存输出未打开、不用于调参或选模，生成器内部验证和聚合审计不等于模型盲测。

单位对等量，族比例由24对构成决定，不宣称六族各1/6。无人物名字，姓名池隔离不适用。既有图题alignment解析器不适用于单位题；新审计复用其TV函数并明确单位特征。core联合TV=0，numeric位数TV=.000597，combo位数TV=.006979，均<=.05。适配运行旧shortcut审计，非恒等族无>50%启发式；恒等换算单报为复制控制，不作非平凡规则证据。run1词表OOV=0。

data/units-contract-replay-v1：188076唯一对话；math32000、reasoning40000、chat40000、essay4076、tools40000、cot32000。来自原twohour、mixed语料及BNU原作文池（补253篇）。只恢复首个user任务标签，不修改其余消息目标。排除全部六能力generalization文件的首任务问题及完整对话，不把通用工具结果/后续短语作为独立任务身份误删。逐行来源见provenance.jsonl，完整排除计数见manifest。

词表、persona前缀、BOS/EOS和问答标签计入长度门；回放全量无OOV且context<=1024，没有静默截断。作文原池不足时通过原始合格文章补齐，没有复制冒充唯一行。

## 冻结证据

| 输入 | SHA256 |
|---|---|
| 单位v2 train | fd658137783a3b5cef09c1606ce056bf0d48fea85e2acb0a44fa59cdc2e83ef4 |
| 回放train | 0c721cd4f668b4f7e358b2c561eee0ea3f18fec812ff38fd1c5e00ab3e83a7c9 |
| 回放manifest | 4f2a88564a21ed88caa61bb22036d5c9e736cc5162e4cbfafdfae8b4ca23a776 |
| run1初始化 | d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e |
| persona | 14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51 |

唯一内容字符/token：单位23882436 + 回放16332701 = **40215137**，不含重复persona、BOS/EOS、问答标签及重复曝光。只按新单位覆盖是2388万，不冒称4000万新规则token；按当前合同总唯一内容门达到4000万下限。原始语料、构建器、全部冻结文件散列在各manifest；父代理全量独立单位核算见out/units-contract-20m-20261203/independent-data-audit.json，回放独立全量核算见data/units-contract-replay-v1/independent-audit.json。

## 验证

各组件测试先红后绿：生成器7、回放9、训练器6（本地torch1项跳过）、评测器6。本地合计28检查，27通过、1因未装torch跳过。远端另跑真实torch数值检查，不把跳过算通过。

```powershell
python -m unittest discover -s scripts -p 'test_*units_contract*.py'
```

Go build/vet通过。首次go test全量在新worktree缺未跟踪历史夹具，并有旧版夹具散列，与本任务无关；仅复制原工作区明确被测试引用的夹具（包括已发布checkpoint只读副本），恢复pinned size数据到原工作区已有散列，再跑go test ./...全部通过。不改测试或生产路径绕过失败。工作区AGENTS及size夹具差异是原工作区现状快照，不属于新增学习方法。

训练器缓存编码/监督位置、长度microbatch、全batch归一化和fused Adam。FP32三更新与旧实现：loss最大2.38e-7、gradient最大3.73e-8、参数最大2.98e-8；bf16三更新在预登记容差内通过，参数最大差2.48e-4，不宣称逐bit等价。证明位于GPU实验目录verify-{fp32,bf16}；源码sha77a3d0070686db34f6207fa782c3decf0cf0d742f3c169cdfab84f6eb13e79f1。数学模型沿用冻结PRIMARY torch_gpt sha0ddce756da3fb498ec33e0485345cea20478e6c3487bb3083aa559ed748f8b15。

新评测器保存完整原文、EOS/换行/长度上限、严格exact、最终值+单位、算式错误标记及gold-prefix答案字段CE。独立审查确认next-token shift和rolling历史；修正严格分数忽略内部空格与原文strip丢失问题。四条合成GPU提示与原generate_batch逐字相同；六能力基线重评复现math5/reasoning67/chat37/essay73.76/tools24/cot42。rubric依然只是代理指标，不能当内容验收。

## 状态

合同/数据缺陷已修正并冻结，代码及数据检查通过；尚不能据此说单位规则或六能力交付通过。训练与最终能力结果另见本次20M训练日志。未部署、未提交、未推送。
