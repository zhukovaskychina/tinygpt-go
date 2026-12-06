# Qwen3.5-9B 私有离线教师：CPU、磁盘与加载合同准备

日期：2026-12-04（北京时间；实验根目录沿用 20261203 名称）。

## 问题与范围

旧教师审稿没有可靠拦住借还方向、位置状态矛盾、破句和断尾；更换教师不能直接视为质量门已经通过。本次按授权准备官方 Qwen/Qwen3.5-9B 独立 snapshot、独立环境与文本兼容路径。学生仍约 20M，不改学生模型、生产产物或冻结语料；purpose 为 offline curriculum review，deployment=false。

状态：**CPU/磁盘准备和代码回归已完成；实际 9B 权重加载与质量校准未执行，仍待主任务按单教师门启动。** 本代理没有创建 CUDA 模型，没有启动新教师服务，没有生成校准答案，也没有训练学生。

## 定位与处理

Qwen3.5 的官方外层 config.model_type 为 qwen3_5，文本子配置为 qwen3_5_text，不能直接沿用旧 Qwen3 的假设。官方 Transformers 5.3.0 发布 wheel 含 Qwen3_5ForCausalLM；该版本 conversion_mapping 的 qwen3_5_text 映射把 `^model.language_model` 转为 `model`，故传实际 text_config 并使用官方文本类，不手工改 checkpoint。官方类仅声明忽略未用 `^mtp.*`、`^model.visual.*`。

`scripts/teacher_course_worker.py` 集中三处原有加载逻辑，供 standalone、resident service、rolling stepwise 共用。Qwen2/3 保持 AutoModelForCausalLM 路径；Qwen3.5 显式官方文本类，local_files_only=True、trust_remote_code=False、无视觉输入。新路径要求 output_loading_info=True，在 `.to('cuda')` 前保存完整 loading info 并检查：任何文本 missing、mismatched、error 或其他 unexpected 都报错；只有上述未用 vision/MTP unexpected 前缀被允许。实际 5.3.0 的 missing/unexpected/mismatched 是 set，已按真实类补失败回归，再无损转为确定 JSON；缺字段不能伪装成空列表通过。

真实 tokenizer CPU 探针发现 config EOS 为 248044、tokenizer EOS 为 248046。两 worker 现在把 model.generation_config 与 tokenizer EOS 合并成严格非负 int 列表，显式传给 generate，同时使用同集合解析；结果保存 observed_stop_token_id。这样不能在 248046 后继续生成再把后续误当 padding 丢掉。Qwen2/3 也使用其实际有效集合。

native thinking 默认显式 False；单请求 True 仅允许已识别的 Qwen3/Qwen3.5 文本配置。stepwise 仍禁止 True。原始 continuation、native prefix、实际 stop token 口径没有通过手工补 thought/final 标签改变。四文件 source guard 仍覆盖 course/service/stepwise/prompt_contract，未新增未冻结的运行时 Python 模块依赖。

## 官方来源与冻结

实际读取：[模型 README](https://huggingface.co/Qwen/Qwen3.5-9B/raw/main/README.md)、[config](https://huggingface.co/Qwen/Qwen3.5-9B/raw/main/config.json)、[官方文本类文档](https://huggingface.co/docs/transformers/model_doc/qwen3_5)、[PyPI 5.3.0](https://pypi.org/pypi/transformers/5.3.0/json)。本地保存固定引用，不以 main/latest 作为可重复身份。

- HF reference revision：`c202236235762e1c871ad0ccb60c8ee5ba337b9a`。
- HF API 原始响应 SHA256：`9de685b4d0529033debfc67848db4bad28da6e151ea51920418fdd4d9979f2b4`。
- PyPI JSON SHA256：`b239782e0a5c79d108287fbdfdc2feb6397c8ef32805e7e36c1f6c880dad309d`。
- transformers-5.3.0-py3-none-any.whl：10,661,827 bytes，SHA256 `50ac8c89c3c7033444fb3f9f53138096b997ebb70d4b5e50a2e810bf12d3d29a`。
- 实际 modeling_qwen3_5.py SHA256：`0e7410f5251e5c324a5628c5340ee3551f7a6a505ce398569fcc3b5f3ac07f7a`。
- 实际 conversion_mapping.py SHA256：`cba24ce0b6db50514ef51375fbd61191a45c0b29f0945c151c39d9d86ccacce4`。

下载为官方 ModelScope Qwen 镜像，逐文件 revision、size、SHA256 在下载前冻结；**没有假定镜像字节等于 HF**。16 个文件合计 19,329,391,941 bytes，均通过预冻 SHA 校验。对独立 HF reference，14 文件相同，LICENSE 不同，ModelScope 的 configuration.json 在 HF reference 不存在；这些差异保留，未改写成“全仓 HF 同字节”。README/config/native chat_template/tokenizer/vocab/merges/index、四个权重分片和额外 processor 配置完整。四权重与 HF LFS SHA 全部一致。

| 分片 | SHA256 |
|---|---|
| model.safetensors-00001-of-00004.safetensors | db6f444b43d318c92f360a13a25561a6a65b10c0631b8ed305a426dbaa6c380e |
| model.safetensors-00002-of-00004.safetensors | 31c7d7e2dd5d207840b31cc59083c8f4c4718959149e0358c0364052bb9a0330 |
| model.safetensors-00003-of-00004.safetensors | 7ec36ba3a4176a44c3c0876ad80c56a2f70c84bf008d82e9501df642f17dadec |
| model.safetensors-00004-of-00004.safetensors | b62b0c4cd7e44edee103ee8f4fe225f246d5e768e07bfd5f25b63a8aa1fdd0c6 |

## 远端目录、进程与实际完成时间

私有根目录：`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1`。model、env、runtime-snapshot-v2 都在该新目录；不覆盖原 7B/8B snapshot/env。

- 下载：`python -u prepare_qwen35_teacher_snapshot.py`，PID560912，00:10:25 开始、00:39:10 完成；固定 download.log，首日志在启动后 30 秒内确认，期间每 10 秒 heartbeat。
- 下载前 expected-model.json SHA256：`2982cb1d11d06efc845eb0413b7f94d8585a4df06790714530229005c071229d`。
- 完成 verified-model.json SHA256：`45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113`。
- download-run-560912.meta.json SHA256：`82ee96c25835e31414466ccd89fb38b4fd2321cc24975c5859117ed9bb5c6cf5`，status=complete，cuda_model_loaded=false。
- 环境成功重试 PID561750，00:16:47 开始、00:27:11 完成，固定 environment-retry2.log。首次 PID561561 在等待 scp 完成前误启动，wheel SHA guard 拒绝，未创建环境；保留 environment.log 和 environment-attempt1.failure.json，不把重试覆盖成一次成功。
- CPU tokenizer/class 探针 PID563954，00:32:29.972 开始，00:32:59.981 完成，固定 cpu-tokenizer-probe.log。

新 venv 由 `/root/miniconda3/bin/python3.12 -m venv --system-site-packages` 创建。固定 5.3.0 wheel 校验后，pip dry-run 先保存解析结果，再把 18 个新 artifact 的 URL/SHA 锁定后用 --no-deps --require-hashes 安装；拒绝替换 torch/nvidia。继承 torch2.12.1+cu130，实际 import 版本 transformers5.3.0、tokenizers0.22.2、huggingface-hub1.33.0、typing-extensions4.16.0。有效发行版身份以 effective-distributions.json 为准，避免遍历系统与 venv 重复 distribution 导致覆盖。旧 7B/8B env 只读观测分别 transformers4.46.3/4.51.3，torch 均2.12.1+cu130，typingext 均4.15.0，没有升级它们。没有安装 fla/causal_conv1d 优化 kernel。

环境 meta SHA256 `07ea5ed5a6726b14f455c8f2433b304dd0d09bfabcb478dc072ece847a149be7`；artifact lock SHA256 `2e69734fa7667fd2b73989ba4715ec320d5ccd9c6690724f45ccfda5f7542780`。torch module、二进制、METADATA、RECORD SHA 见 cpu-import-compatibility.json（SHA256 `539ceb2de281dbf991c4352cd56e993f80476791825a4fdd94126bee8558f105`）。

## CPU 与回归证据

实际新环境导入 Qwen3_5ForCausalLM、解析真实 outer/text config、检查 forward 的 logits_to_keep。真实 TokenizersBackend 读取模板，False 的 native assistant prefix 自带空 think 区块，True 保留 native 开头；不是人工拼接。实际 special IDs 为 endoftext248044/im_start248045/im_end248046/think248068/close-think248069，有效 EOS=[248044,248046]。用真实 5.3.0 LoadStateDictInfo 的空 set 通过、文本 missing set 拒绝，整个探针 cuda_initialized=false、model_instantiated=false、model_weights_loaded=false。报告 cpu-tokenizer-template-compatibility.json SHA256 `4663ada6ff9e5eec6e1daccc23b65c5edd83630e1e73c30f04cac5e0db9a33ba`。

先保存 loader、实际双 EOS、缺失 loading info、真实 set 返回值的失败回归，再修改实现。最终：

```powershell
python -m unittest discover -s scripts -p 'test_teacher_*.py' -v
python -m unittest discover -s scripts -p 'test_prepare_qwen35_teacher_snapshot.py' -v
& C:/Users/zx187/go/go1.27.2/bin/go.exe build ./...
& C:/Users/zx187/go/go1.27.2/bin/go.exe vet ./...
& C:/Users/zx187/go/go1.27.2/bin/go.exe test ./...
```

35 teacher tests + 2 snapshot selector tests通过，Go build/vet/test 均 exit0。fake generate 分别在两个真实 EOS ID 停止，验证 single/rolling 的实际 options、观察停止证据、原 assistant 历史保留；原 Qwen2/3、resident 复用/source guard/STOP/resume/thinking/length 等回归仍通过。代码测试通过不等于模型能力通过。

本地证据根：`out/balanced-course-training-20261203/qwen35-cpu-preparation-v1/`。teacher-tests-final.log SHA256 `8bc4276722246c192e9a37404d4f837f52f2e88def9736f66d79a8adfd0dc4ba`，snapshot-tests-final.log SHA256 `da4262cb92324a5ba2d35bf1f5c6f0b88729e313da9a9d144122cc8bbc9206ce`；Go 逐命令 exit/logSHA 在 go-checks.json。原 runtime 四文件快照、逐文件 unified diff、red/green logs 都保留。

最终 runtime-snapshot-v2 的四文件 SHA256：

| 文件 | SHA256 |
|---|---|
| teacher_course_worker.py | e9ae646eb8384bc50a81b4330a7284576d9571384e531e8fb1f585b588d65e7b |
| teacher_queue_service.py | 2829512bb2df2d18558b1294ce6bd4bab19ec2bd29242fbf9dea76c542c8e6df |
| teacher_stepwise_worker.py | a223e420539d5f98370c15489ed62ac76555043e836e6b37ca182f492ebe21c5 |
| prompt_contract.py（未改） | ec3a79640f5a8c9989eca0fe03a468ea5414a377087325b6cd1216474c50ddbb |

runtime-snapshot-v2.tar.xz SHA256 `b1953537770543add27ee4f819cefaf6d80d48a00a75fcafb0989dbee32f26db`；snapshot.manifest.json SHA256 `cf5926faf8c931a13586e47529cb9c646baacb0e6cc96199cf0780d2da3e3f83`。中间 runtime-v1 保留但不用于新服务。CPU 证据归档 cpu-evidence-v1.tar.xz SHA256 `0b6892bf1af6ddfee4c026ff9e4bbc24d051799e096ee4715a278aa7e228dee4`；完成下载日志/meta归档 complete-evidence-v1.tar.xz SHA256 `9a35d013080ee1b9e9b98199d6ab5246941fdc86b1a573f3fdcb587376c8e339`，已下载并校验、解包到 remote-complete-evidence-v1。只回传日志/meta，不回传20GB权重，不上传用户语料到公开API。

## 未解决与下一门

本次不能断言 Qwen3.5 审稿更好。主任务下一步须用新 snapshot/env/runtime-v2，按其已确认的单教师门真实加载，保完整 loading info，任何文本参数缺失或 shape mismatch 立即失败；通过后才做原授权小12校准，逐条独立比较语义错漏。native reference 路径性能、实际权重加载报告和校准质量均待测，不依据 model card 承诺扩数千审稿或放行旧数据。
