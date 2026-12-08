# 2号机 rules-60-40 旧产物清理

日期：2026-12-04。

问题：用户明确授权释放2号机系统盘 `/root/runs/rules-60-40`（初查占用9449168896字节，约8.80GiB）。本次只作用该目录，用户选中的数据盘direction-course-big/direction-course/direction-dag-big不在删除范围；不触碰当前课程、教师、生产权重或进程。

根因：历史训练保留最终权重及15个中间检查点、两份训练输入和评测产物，训练早于本次且日志已有finished_at。不是GPU进程写入异常。

处理：先保留最小可恢复材料到本地新目录；中间检查点及字节码按本次授权不保留。两份训练输入本地已有，SHA逐字节核验一致。其余46个文件486448885字节（最终权重+meta、日志、评测输入和原始结果、脚本、manifest）通过SSH直接xz流式传到本地；备份验证前不删除。

身份：remote-before.json记录resolved=/root/runs/rules-60-40、device=66、inode=8599037311、root非符号链接及65个文件大小/mtime；保留46及两训练输入另记录SHA256。端口32837、公钥仅认证、StrictHostKeyChecking=yes。

证据目录：`out/gpu2-cleanup-20261204-rules60-40/`，remote-before.json、local-input-verification.json、final-weight-logs-evals-sources.tar.xz和backup-stream.log。备份为新建、不覆盖既有权重，Git check-ignore确认归档在ignored out子目录。

状态：归档流正在完成；待独立读取归档逐成员SHA验证、立即重新核目录身份/全量文件/活跃引用后才删除。实际删除、前后磁盘变化和完成时间追加在下方。无源码改动、无训练/推理测试或能力结论。

## 完成证据

首次单线程xz流的本地等待300秒超时，但远端继续输出直到归档完整结束；第一次在文件仍增长时读取出现EOF，不据此删除。之后重新读取原归档，46成员SHA/大小和完整XZ EOF校验全部通过，因此保留原归档；已仅终止本任务冗余的并行重传压缩器PID2447，未停止训练/蒸馏。归档SHA256 28ba69a3c97e81aecbbcf3216b1c769378a15700fb306cf2ab7c0c499e957d2d，大小146384096字节。两份训练输入见local-input-verification.json。

立即删除前重新验证固定绝对路径/realpath/owner/dev/inode、全部65文件size+mtime、无符号链接和全进程cwd/fd/maps/cmdline引用；无活跃holder。只对明确授权目录调用FD防符号链接的shutil.rmtree，未停止任何进程。

结果：{"status": "deleted", "target": "/root/runs/rules-60-40", "started_at": "2026-12-04T10:14:28+0800", "finished_at": "2026-12-04T10:14:29+0800", "target_allocated_bytes": 9449168896, "system_before": {"source": "overlay", "size": 32212254720, "used": 18208124928, "available": 14004129792, "use_percent": "57%", "mount": "/"}, "system_after": {"source": "overlay", "size": 32212254720, "used": 8758956032, "available": 23453298688, "use_percent": "28%", "mount": "/"}, "system_available_delta": 9449168896, "data_before": {"source": "/dev/md0", "size": 53687091200, "used": 51640000512, "available": 2047090688, "use_percent": "97%", "mount": "/root/autodl-tmp"}, "data_after": {"source": "/dev/md0", "size": 53687091200, "used": 51640000512, "available": 2047090688, "use_percent": "97%", "mount": "/root/autodl-tmp"}, "live_holders": [], "removed_files": 65, "composition_directory_preserved": true, "direction_directories_preserved": {"direction-course-big": true, "direction-course": true, "direction-dag-big": true}}

最终状态：已清理指定旧目录；实际系统盘空间变化见deletion-verification.json，与目录du分开报告。1号机没有连接或修改；2号课程/作文目录及三个direction目录保留，数据盘未执行删除。归档仅保最终checkpoint和上述证据，不保留15个中间checkpoint；原训练集本地已有SHA一致副本。无源码改动、无训练/推理能力验收声明。

收尾：并行重传子进程已终止，其父SSH已返回退出码1/BrokenPipe（人为停止冗余重传的预期结果），未当作成功归档。已仅unlink本任务新建的58810368字节partial8临时归档，保留backup-parallel8-stream.log；原单线程完整归档146384096字节再核SHA仍为28ba69a3c97e81aecbbcf3216b1c769378a15700fb306cf2ab7c0c499e957d2d。原本地300秒等待超时没有生成backup-stream.log，此处以archive-verification.json与完整XZ校验为恢复证据。用户追问的作文数据未删除；只在2号机执行固定旧目录清理，1号机未访问或变更。
