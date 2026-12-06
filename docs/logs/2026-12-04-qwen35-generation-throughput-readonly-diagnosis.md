# Qwen3.5-9B生成吞吐：只读诊断与CPU zeros反证

日期：2026-12-04，北京时间。状态：慢速现象确认，单一根因未定位；CPU初始化阈值作为主要根因的假设未被小探针支持。主任务另决定同输入真实生成A/B，本代理没有停止服务、安装包、修改worker/环境或新开CUDA模型。

## 实际现状

现有服务PID565602，新9B常驻实例model_load_count=1。任务0004_writing_v8_remaining176于00:52:19开始，batch12/native thinking=False/T0，首批日志直到约00:57:05才出现：12条、全部EOS、3248有效生成token、总耗时286.4秒。raw每行分摊elapsed_seconds求和286.288秒，最大输出338 token，最小182；输入332–347 token。**不是等到1300长度上限**，也不能用一个特别长的输出解释本批耗时。

worker.log确认 `teacher_model_ready reused=True elapsed=0.0s memory_mib=17086`，从未重新加载。首批峰值 torch.cuda.max_memory_allocated=18809 MiB，无OOM-retry。service.stdout.log只有最初一次14.40秒模型加载，不能把节省加载时间当生成吞吐已解决。

00:56:27只读ps：R运行、149线程、RSS1922536kB、VmSwap0、累计%CPU603。00:58:07.688–00:58:13.169第二次/proc采样，累计86.49 CPU秒，约16核心在工作（该窗口含命令采集开销，不当精确profiler）；GPU利用率6%、显存23746 MiB、报告free338 MiB、功耗约53W。不是“GPU低利用率所以卡死”。首批真实完成是有效进展证据。

driver占用23746与PyTorch峰值allocated18809不同；余量较小值得注意，但差额可以包括缓存预留/运行时开销，**没有当前进程memory_reserved/分配失败证据，不能断言显存紧已造成CPU offload或allocator抖动**。加载路径没有device_map/offload设置；从未尝试就地attach或改变缓存。

## 已有相邻请求比较（非严格因果A/B）

| 请求与批 | 有效token总数 | 最大单行token | 批秒数 | token/s |
|---|---:|---:|---:|---:|
| thinking审稿，batch3第一批 | 12288 | 4096 | 182.156 | 67.46 |
| thinking审稿，batch3第二批 | 12288 | 4096 | 183.043 | 67.13 |
| nonthinking审稿，batch6第一批 | 946 | 297 | 18.146 | 52.13 |
| nonthinking审稿，batch6第二批 | 1178 | 417 | 21.750 | 54.16 |
| nonthinking作文，batch12第一批 | 3248 | 338 | 286.288 | 11.35 |

前六thinking均length，不能作为合格审稿；本表只描述性能。审稿T0.6和作文T0、任务/内容/批量不同，不能仅凭此把差异全部归batch。新作文输入也更短、最大输出不比旧审稿最长行长，因此“只因cap/等最长行”不足以解释约5倍吞吐差。

## 实际已安装源码位置

以下均读取现有固定Transformers5.3.0/系统Torch2.12.1+cu130源码/headers，不安装新包，不靠推测引用其他版本。完整路径、行段和SHA见新证据目录installed-source-evidence.json。

`.../env/lib/python3.12/site-packages/transformers/models/qwen3_5/modeling_qwen3_5.py`，SHA256 `0e7410f5251e5c324a5628c5340ee3551f7a6a505ce398569fcc3b5f3ac07f7a`：

- 295–297、495–505：fast path需causal_conv1d及FLA操作；实际服务首日志明确缺库回退torch，env目录无fla/causal_conv1d。
- 324–400：prefill torch_chunk_gated_delta_rule使用FP32临时量、chunk64及Python循环；缺融合算子具有额外开销，但没有分阶段profile，不宣称286秒全在prefill。
- 404–443：decode torch_recurrent_gated_delta_rule使用多个FP32逐元素/归约操作。420行 `torch.zeros(batch_size,num_heads,sequence_length,v_head_dim).to(value)` 默认先CPU初始化再转目标device。不能把它口头称为纯GPU创建。
- 523–529、591–618：缓存已有状态且seq_len=1时用recurrent路径；否则走chunk，并写回recurrent_states。
- 1331–1344及类cache的154–156：use_cache时建立Qwen3_5DynamicCache，以最后linear层conv_state判断已有状态。worker显式use_cache=True，没有代码证据说明每步全量重算；未对当前进程动态trace其cache。

`transformers/generation/utils.py` SHA256 `9f248fb51b03a41f07f841bfeedd65ca296afd68a836e48085f66ada7c29215a`，2716–2797：整批unfinished mask，EOS行后续填padding，所有行结束才退出generate；worker在generate返回后一次写完整批。确有最长行等待，但本次最大338、全部EOS，没有隐形1300上限行。

`transformers/utils/import_utils.py`740–747（SHA256 `341bad501481fedd349cd9b063c10131ec8df08f9564e3f9594e04b90ccc7a31`）明确FLA需存在且版本≥0.2.2，causal_conv1d也需存在；本次不据“装一个库”承诺两条路径都优化成功，不安装未固定kernel。

## 单独请求的CPU-only检查与否定结果

静态线索：实际模型32 value heads×128 value dim，单token输出zeros在batch6为24576元素、batch12为49152元素。现装Torch include/ATen/TensorIterator.h第79行GRAIN_SIZE=32768，for_each默认该值；native/cpu/Loops.h的cpu_kernel使用该默认grain。结合高CPU使用，提出跨CPU并行初始化阈值的假设。**阈值本身不证明此调用会成为主瓶颈。**

主任务随后明确授权仅CPU小探针。新子进程隐藏CUDA，不触碰常驻进程；两arm只改变子进程OMP_NUM_THREADS。相同dtype=float32、shape=(6或12,32,1,128)，各5次预热、固定40次timed调用，get_num_threads与interop均实际记录。每次只计CPU torch.zeros，不计import、CUDA转移或完整模型。

| arm | num_threads / interop | 24576元素均值 | 49152元素均值 |
|---|---|---:|---:|
| 原默认 | 64 / 64 | 0.069925ms | 0.041240ms |
| 仅OMP_NUM_THREADS=1 | 1 / 64 | 0.026838ms | 0.035497ms |

PID568104：01:00:47.277926–01:00:47.770875；PID568265：01:01:09.181294–01:01:09.273960。两arm CUDA_VISIBLE_DEVICES空、cuda_initialized前后false；所有张量device=cpu，没有构造model。**49152没有复现数量级断崖，该小探针不支持把286秒主要归因于单独zeros初始化。** 不能将1.16倍的49k微操作变化宣传成完整生成会有5倍提升，也不能将否定结果删掉。

## 最小后续验证建议

由root控制当前任务的有目的停止/保存raw与重启，不由本代理执行。保持原首12完整jobs/模型SHA/worker四源SHA/T0/seed/batch12，只在新服务进程设OMP_NUM_THREADS=1做真实生成单因子A/B；检查完整逐字输出、EOS、tokens、耗时与CPU/GPU状态。该设计检验广义线程/调度开销，尚非已证明有效的修复。另若试batch6也需同jobs单独变batch，不与线程数同时改变。

先做上述小控制，再决定是否在独立新env固定FLA/causal_conv1d版本与artifactSHA做兼容/数值回归；本次没有授权安装，也没有必要凭泛泛“快路径”直接改当前冻结环境。当前根因仍未定位，可排除“重加载”“本批撞1300上限”“当前无任何进展”，不能排除参考实现、CPU/GPU调度或其他kernel批量性能因素。

## 可复核产物

本地目录 `out/balanced-course-training-20261203/qwen35-throughput-readonly-diagnostic-v1/`：

- process-and-request-observation.json：两次proc/GPU采样、三请求完整worker日志、状态与逐行token/时间元数据，SHA256 `1212c72ddb8d513f614d3ba8d3f570b3945c99d53d68a6a0c791b151239344d4`。
- installed-source-evidence.json：实际源码行段/SHA和仅特定线程allocator环境变量的观察，SHA256 `b5de08ba5c7dc0ea2afd4c684166136ee09410aaf67409f33006ea9751f88bd6`。
- cpu-zeros-default-vs-omp1.actual.json：每arm全部40个逐次时延、PID、时间戳与CUDA未初始化证据；SHA见summary.json。
- summary.json：原始文件SHA、实际批吞吐和CPU小探针摘要；明确CPU假设未受支持，不宣称完整生成改善。

此为只读性能问题定位及授权CPU控制，不是学生训练或新模型能力验收，无新的学生checkpoint或六能力通过结论。
