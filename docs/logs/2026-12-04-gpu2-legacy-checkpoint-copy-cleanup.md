# 2号机旧实验检查点副本清理

- 日期：2026-12-04，Asia/Shanghai。
- 问题：2号机 `/root/autodl-tmp` 50 GiB 数据盘仅剩约1.8 GiB；用户确认1号机有备份，明确要求删除2号机旧实验检查点副本。
- 根因：数据盘保留了12月1–2日旧实验权重及压缩副本。非当前蒸馏任务输出。
- 授权范围：仅此前列明的 `archive/ckpts`、`direction-course`、`direction-course-big`、`direction-dag-big`、指定 `anchored-*`、`G-*` 和 `char-tools-continuation-20261202-v2` 内27个具体旧检查点，合计9,161,611,067字节（约8.53 GiB）。不清理教师、编码缓存、数据、日志、评测、元数据或生产权重。
- 备份限制：1号机既有SSH入口33090连续两次关闭连接，未独立核实用户报告的1号机备份。找到部分本地副本；为完成删除，额外在2号机系统盘 `/root/gpu2-legacy-checkpoint-recovery-20261204-v1/verified-checkpoints.tar.gz` 保存全部目标并逐成员流式还原计算SHA256，核对成功后才允许删除数据盘旧副本。该恢复档案保留，不在本轮删除范围。
- 精确证据目录：`out/gpu2-legacy-checkpoint-cleanup-20261204-v1/`。`inventory.exact.json` 保存路径、源SHA、大小、设备/inode、纳秒mtime/ctime（字符串避免JavaScript整数精度损失）；27个目标的原始逐文件清单可从该文件恢复。
- 执行：先只读核查源，再建立并校验恢复档案；删除前再核源文件身份和SHA，扫描 `/proc/*/{cmdline,fd,maps}` 拒绝活动使用者，显式逐文件 `unlink`，无递归目录删除。保留兄弟文件stat清单前后相等；验证自然对话任务同PID仍运行。
- 过程记录：首次本地备份因纳秒时间在JavaScript JSON中损失精度被身份检查拒绝，未删除文件；改为字符串后远端流向本地仅约0.3 MiB/s，停止本次专属SSH，44.7 MB未完成文件仅为无效中间产物，不当有效备份。改用系统盘就地压缩恢复档案。首次系统盘执行因Windows命令行长度限制在启动前失败，无远端变更；改stdin传脚本。
- 状态：已解决，2026-12-04T11:41:29.322616+08:00完成27个旧检查点副本删除，原文件总计9,161,611,067字节。数据盘空闲从1,893,076,992增至11,054,731,264字节，实测增加约8.53 GiB（有并发蒸馏写入）；当前约10.3 GiB空闲。
- 恢复：系统盘保留压缩档案4,889,991,918字节（约4.55 GiB），SHA256 `f61c6e250fa7c01620fd2416da7b344098c3a6de22cc948a18c3eac3a1097aee`；27个成员均流式还原后与原始SHA一致，删除前源重新核SHA一致。1号机用户报告的备份未动，未独立验其SHA，不能将本次核验描述成1号机备份验证。
- 保留验证：1306个非目标兄弟文件前后大小/inode/mtime/ctime完全一致；教师模型、环境、当前自然对话产物、历史原始数据、元数据、日志和评测均未删除。无进程停止；自然对话任务PID3899仍运行。目标删除后另发独立只读检查，27/27路径均不存在，磁盘及同PID任务状态写入 `postcheck.log`。
- 最终证据：本地 `result.verified.json`、`system-recovery-and-deletion-v2.stdout.log`、`inventory.exact.json` 与 `postcheck.log`；远端 `/root/autodl-tmp/gpu2-legacy-checkpoint-cleanup-20261204-v1/deletion.receipt.jsonl` 逐文件fsync保存删除路径、SHA、时间和空间；系统盘恢复目录的 `recovery.manifest.json` 保存逐成员SHA及恢复档案身份。两个失败/中止的本地不完整压缩中间产物已精确删除，失败日志保留。
- 验收边界：这是文件清理与恢复校验，不涉及生产代码构建、模型训练或部署；不声称模型能力通过。按用户明确删除授权执行，无额外确认要求。
