# 常驻教师宿主线程单变量真实生成对照

日期：2026-12-04。

问题：9B作文生成首批12篇，最长输出338token、总3248token，耗286.288秒，而此前batch6审稿12题40秒左右。不能以加载、等待最长行或1300cap解释。只读定位见2026-12-04-qwen35-generation-throughput-readonly-diagnosis.md：多核CPU繁忙、GPU低利用，无OOM、无swap、已回退PyTorch；CPU zeros微探针没有支持‘跨32768初始化阈值为主因’，该假说不当结论。

根因：真实单变量对照确认宿主线程配置在此模型/环境/负载造成严重生成开销；具体CPU算子贡献尚未profile定位，不能冒称zeros本身已是唯一根因。

处理：v4当前任务在完整batch边界STOP，24/176篇全部EOS完整原文保存，01:01:40任务停止，服务退出/PID565602消失。新v5启动前实际GPU无计算进程，原meta及显存释放证据保留在prior-v4-shutdown-observed.json。保持同一模型manifest、runtime-v2四源码、Python环境与完整job记录，只在新进程env覆盖OMP_NUM_THREADS=1；启动前CPU probe get_num_threads=1、interop64、cuda_initialized=false。既有env无装包、无worker数学或采样代码改动。

新resident PID568546，01:02:49开始加载，真实加载19.7368秒；随即复用。先对v4完成的首12逐条相同jobs重新生成：batch12/T0/seed20261204/repetition_penalty1.05/nativeFalse/max1300完全相同。01:03:21至01:03:42，12/12 EOS，总3248token，实际model.generate耗21.275724秒。对12条逐项原文、完整jobSHA、输入SHA、prompttoken数、completiontoken数、观测停止ID与有效EOS集合全部精确相等。不是静默清洗后匹配，不是新作12篇。

{
  "rows": 12,
  "all_fields_equal": true,
  "comparison_fields": [
    "raw_text",
    "job_sha256",
    "input_sha256",
    "finish_reason",
    "prompt_tokens",
    "completion_tokens",
    "observed_stop_token_id",
    "effective_eos_token_ids"
  ],
  "old_elapsed_seconds": 286.2880804669112,
  "new_elapsed_seconds": 21.275724177248776,
  "speedup": 13.456090992806427,
  "old_total_content_tokens": 3248,
  "new_total_content_tokens": 3248,
  "old_raw_file_sha256": "1a108b4a29c5c176142133e59e20b89af415957d4e0771d2218a2df84f5811e7",
  "new_raw_file_sha256": "fb37cce53df8857243385660b38f90db2ab89ee320e23bc7a5fa185c44749626",
  "only_intended_process_override": {
    "OMP_NUM_THREADS": "1"
  },
  "new_works_increment": 0,
  "not_student_training": true,
  "not_inference_quality_gain": true
}

证据：out/balanced-course-training-20261203/teacher-service-v5-omp1-control/same12-completed-evidence-v1含完整raw/meta、逐行比对、sourcejobs、模型和源码SHA、源v4停机观察与CPU线程probe。对照raw SHAfb37cce53df8857243385660b38f90db2ab89ee320e23bc7a5fa185c44749626。v4全24原文SHA1a108b4a29c5c176142133e59e20b89af415957d4e0771d2218a2df84f5811e7。首次12基准prefixSHA160e0feed8d1840bab58bade836e29a362c0d603cc791f6092f938fd1e873e73。归档均xz传输。重启一次为已观测性能异常的有目的实验，不是跨批重新加载；同session后续持续复用，不产生并发教师副本。

状态：此12篇生成吞吐问题已用单变量对照解决，约13.456倍；不把这个速度推广为学生训练或整个课程总提速。常驻模型继续任务0002_writing_v8_remaining152，排除v4已完成24，新输入SHA18a6ebd436274e8b100b220244918e18cb4c918f1f043fbaceb4769b0e2c8229，完整冻结于data/balanced-writing-v1/body-batch-v8/qwen35-remaining152-omp1-v1。所有新文仍为待独审草稿，教师自评分不可信；未开始20M学生训练、迁移或推理。正式学生前仍须STOP并确认新resident释放。
