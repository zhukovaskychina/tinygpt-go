# 公开推理数据获取报告

2026-11-27 UTC。`reasoning-fetch` 已下载并校验 bAbI v1-2 与 PrOntoQA-OOD。结果位于 `data/reasoning-sources/v1/manifest.json`。本次交付范围为公开数据采集、原样保存、完整性验证和清点。中文语义转换、数据混合和模型训练留待后续实验。

|原始归档|来源版本及许可|字节数|SHA256|
|---|---|---:|---|
|`babi/babi_tasks_1-20_v1-2.tar.gz`|S3 镜像 v1-2，CC BY 3.0|11,745,123|`84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c`|
|`prontoqa/generated_ood_data.zip`|作者提交 `0a6412b6fddf46324a1cb96e066dd7b3d89b87d6`，采用同提交仓库所附 Apache 2.0 文本|5,431,791|`0becba04e1e1eb80593709c6a3db2a46badd5587a29587ffaeb68ed5068c9de9`|

两包和四份来源文件的下载完成时间为 `2026-11-27T14:38:47.3122925Z` 至 `2026-11-27T14:38:50.9691886Z`。清单保留各文件的来源 URL、长度、校验值、UTC 时间及署名。bAbI 数据许可依据是固定提交 `021d7aeb7307b7856dd0632f92827bc607dc2f1b` 的数据卡。S3 镜像的发布者校验值未见于已查来源，命令锁定本次获取并检查过的字节。PrOntoQA 的归档、许可证和 README 均取自同一提交。作者 README 记录了 2024-10-17 的数据重生成。[bAbI 原作者仓库](https://github.com/facebookarchive/bAbI-tasks) · [固定版本 bAbI 数据卡](https://huggingface.co/datasets/facebook/babi_qa/raw/021d7aeb7307b7856dd0632f92827bc607dc2f1b/README.md) · [CC BY 3.0 法律文本](https://creativecommons.org/licenses/by/3.0/legalcode.txt) · [PrOntoQA 固定版本 LICENSE](https://github.com/asaparov/prontoqa/blob/0a6412b6fddf46324a1cb96e066dd7b3d89b87d6/LICENSE) · [PrOntoQA 固定版本 README](https://github.com/asaparov/prontoqa/blob/0a6412b6fddf46324a1cb96e066dd7b3d89b87d6/README.md)

## 数据清点

|bAbI 英文 `en-10k`|训练原始故事数|训练题数|官方测试原始故事数|官方测试题数|
|---|---:|---:|---:|---:|
|qa1|2,000|10,000|200|1,000|
|qa2|2,000|10,000|200|1,000|
|qa3|2,000|10,000|200|1,000|
|qa9|2,000|10,000|200|1,000|
|qa10|2,000|10,000|200|1,000|
|qa18|1,978|10,000|199|1,000|

12 个文本的本地副本与归档成员逐字节一致。每个文件的大小、SHA256、故事数和题数在清单中可查。`babi/extracted/official-test/` 单独保存官方测试，训练和语义改写应避开这六个文件。清单中每个训练任务附首个故事最多 16 行和每行最多 320 字符的原文片段，官方测试只有统计元数据。

训练片段初读表明，qa1 直接追踪人物最近位置，qa2 和 qa3 涉及取物及随后移动。qa9 出现明确离开和转移位置，qa10 出现二选一位置以及后续事件覆盖。qa18 同时使用更大、能容纳及传递比较。后续中文构造题须逐项复核时序、关系方向和标签规则。

PrOntoQA ZIP 内 79 个条目已读取校验 CRC，声明的解压总字节数为 48,629,276，最大单条目 1,182,724 字节。清单保存名称、解压大小、压缩大小与 CRC32。第二轮导入前可直接从保留的 ZIP 读取。ProofWriter 留待独立数据许可核实，GSM8K 与 FOLIO 留作后期候选。

## 复现及验证

在项目根目录执行以下命令。本次使用 `C:/Users/zx187/go/go1.27.2/bin/go.exe`。

```powershell
go run ./cmd/reasoning-fetch
go test ./cmd/reasoning-fetch -count=1 -v
go vet ./cmd/reasoning-fetch
```

- 初次正式执行经 HTTPS 获取 6 个固定文件，实际完成 bAbI 解包与 PrOntoQA 条目 CRC 校验。第二次执行 6 个文件全部走本地长度与 SHA256 校验。清单 SHA256 保持 `d49378c86f97f213eea9682f2a7704e8778561360481b272175f1ecb77aeebe6`，六个官方测试文件的修改时间保持一致。
- 命令使用 Go 标准库。请求限时 2 分钟，响应长度由固定资产长度限制。当服务器返回可接受的分段时继续写入，用整个文件的 SHA256 才可发布。忽略 Range 时改用服务器完整响应，错误 Range、实体校验值变化、不可满足 Range 或补齐后哈希不匹配时重试完整请求。中断恢复和异常分段在 `httptest` 中验证。
- 归档对路径、链接、重复成员、单文件 64 MiB、总量 256 MiB 和 4,096 个条目的限制均在读入时生效。测试覆盖 TAR 选择范围、路径穿越、Windows 设备名、符号或硬链接、大小边界，以及 ZIP 的不安全路径、链接、大小和 CRC 失败。独立 Python 标准库复核了 6 个原始文件、12 个 bAbI 归档成员的字节与统计，以及 79 个 ZIP 条目的大小和 CRC。下载与解包生产入口均由 Go 执行。
- UTC 时间以原始本地下载的完成文件修改时间为准，同一目录复跑可沿用。另行复制数据时应连同已有清单保存溯源时间。使用 `-out` 可指定独立目录，同一输出目录按单进程使用。
