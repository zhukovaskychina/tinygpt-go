# v14首100高年级任务输入核验与常驻生成

日期：2026-12-04。

问题：在同一6000来源作品/3000高年级完整习作准备范围继续补量；保持全课程能力权重目标，不把卡片和生成数认成合格作文数。

当前冻结输入`data/balanced-writing-v1/body-batch-v14/1201-1300-frozen-v1/`：jobs SHA `1684fbd19bbb79d9fb9f2ada4d33c382ccd09ecb0d0c8d4d1334cd4ce348978c`；cards `0ac0b7fde07cd1eaf5f41bd652853a59fbce04a1bd8e450936133fcc3832574e`；student Questions `ac0a49f70ab2841dff9e9e0d0f2c8d98c08f5c718d47141cf6a4e23dd5c92e17`。G4/5/6=25/30/45。100身份/hash/具体brief/Q/年级一致、无六标签与封存640实体，100 whole-job合同通过；root实际抽看前3普通、全部5文书、2梗概感受任务，不冒全100语义独审或正文已看。

0023于`2026-12-04T06:21:00+08:00`开始，首秒日志reused=True/model ready0.0s，继续唯一常驻教师PID568546，未再加载或新开教师副本。T0，batch12，seed20261204，repetition_penalty1.05，native nonthinking，已固定的worker/model SHA身份不变。固定日志`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0023_writing_v14_first100/worker.log`。

复现：`verify_v14_first100_inputs.py`及owning `validate_teacher_job_contract`已实际执行100条；`submit_resident_teacher_v5.py --request 0023_writing_v14_first100 ...`只入既有队列，不from_pretrained。状态：输入合同核验已完成、生成进行中，raw/完成meta/实际正文及题文复核未完成，不宣称100合格或6000达标。后1301–1400由essay作者准备；无学生训练/迁移/部署，所有training_ready=false、deployment=false。训练调度提案异步选择仍pending，不因教师继续生成视为批准新版学生训练器。

阶段：0023实际于2026-12-04T06:23:37+08:00结束，100条全部观测EOS，实际33117生成tokens；raw SHA 8d72fbaddd402fa4cb3062a606927976a5c9a0e4c4e196c9bb4ee0113252c59c，meta cd6e1d2dbebd864f6d9b9d408a9803ed16a757670324f11e3234faddbfbfbfd1，archive 64f41044a22b09d22b38cba7fa09f1220b2ca3086296ae55860a329941c6b6be。collection和raw均在新目录保存；同一model_instance/load_count1。按父ID绑定自然问题和原正文，all paired SHA e3a3073d98ccf7429975f88daaa5668ffe9d0b47d5be8d9c1563d9c89cc510b7；first50 9470594ab7f1df0f07279797e03abc87e832b622e289c989fdec7958bb5720f7；last50 a17419c85eb5479dd1b1d8d43a01d2e337c3c80336242261d06232b4f89e687f。绑定后实际六标签0，正文和题文质量复核仍未完成。
