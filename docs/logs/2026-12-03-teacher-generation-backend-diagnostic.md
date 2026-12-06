# 教师漏轮的单条/批量与重复惩罚对照

- 日期：2026-12-03（Asia/Shanghai）。
- 问题：离线教师生成自然对话时，实际轮数小于请求，不能将生成任务当合格课程；排查是否是批量推理或重复惩罚造成。
- 根因：未完全定位。短输出/角色和内容错误确实存在；当前六题对照没有证据表明仅改batch或重复惩罚即可解决。不是学生能力实验。
- 处理：固定同一教师、六份真实原system/prompt、seed、贪心温度0与解码器，依次比较batch1/penalty1.05、batch6/1.05、batch6/1.0。原模型generation_config本来也是1.05，新worker仅开放显式参数并记入meta，默认不变。所有原raw保留，未修改学生权重。

## 证据

目录 `out/balanced-course-training-20261203/teacher-backend-diagnostic-v1/`：design/jobs、三臂raw/meta/log、analysis.json。输入job与各raw SHA在analysis，教师12文件固定清单在teacher-pilot-v2/teacher.verified-model.json（manifest SHA4131ac66ca1b69d7747f1b990f776f4b316052b6eaadccbff5e909892292d2cc）。实际worker/root协调脚本在scripts，原worker版本另存为GPU侧teacher_course_worker.v1.py及本地pilot-v2源码快照。

| 控制 | JSON有效 | 轮数满足请求 |
|---|---:|---:|
| batch1 / penalty1.05 | 6/6 | 4/6 |
| batch6 / penalty1.05 | 6/6 | 4/6 |
| batch6 / penalty1.0 | 5/6 | 4/6 |

三臂相同两个请求N2/N8仍漏轮或坏JSON；N3/N5/N3/N6轮数相符。单/批输出部分字词不同，不能冒称逐字一致；这个窄控制也不能证明整个后端无误或内容合格。当前不改默认1.05，不把新教师回包错误归为学生零分。

GPU日志目录 `/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-backend-diagnostic-v1`；协调完成 `2026-12-03T20:58:14+08:00`，三臂均退出0、meta含完成时间。`run_teacher_backend_diagnostic.py`按顺序运行，无并发争抢GPU，无学生训练。

## 状态

部分解决：完成这两项候选原因的窄对照，未找到单一根因；自然对话改为离线用户轨迹加逐轮assistant生成，再检查真实历史依赖。整体课程仍未ready，不以代码/轮数通过代替内容正确或小学能力。
