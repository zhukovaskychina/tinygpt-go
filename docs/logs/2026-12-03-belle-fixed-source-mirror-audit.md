# 固定Belle多轮源镜像只读核查

日期：2026-12-03。

问题：旧候选把每message限制100字符、全对话300字符，恢复2048合同较长自然对话候选需要完整同源；主任务已证HF和mirror下载慢，不能以其它BELLE库顶替。

根因：当前没有取得完整固定源的备用路线，未定位网络慢原因。本轮官方固定revision文件页再次确认SHA45cd6505d320e6ecb09801ffdb7103809c6ab41fed26e2d514d30469614ea2cc，原固定大小990032546bytes。主任务之前的partial仍不是已验证来源。

处理/证据：只读官方BELLE GitHub README未见ModelScope镜像链接；对ModelScope域名分别检索精确文件名、BelleGroup+multiturn和中文多轮名称，未定位可验证同源仓库。找到的ModelScope generated_chat_0.4M是不同角色对话库，明确排除；没有猜造仓库下载地址。官方固定页：https://huggingface.co/datasets/BelleGroup/multiturn_chat_0.8M/blob/dc32eb8955e10ae1cd4189a50a566ef8f8254a65/multiturn_chat_0.8M.json ，官方项目：https://github.com/LianjiaTech/BELLE 。本轮只读SSH在/autodl-pub/data做maxdepth3及6的*belle*文件名检查，均退出0且零匹配；根目录为ImageNet/COCO/Aishell等公开视觉语音目录，清单和完整命令存out/balanced-course-training-20261203/belle-fixed-source-route-audit-v1/report.json。未枚举归档内部、任意改名文件或更深目录，搜索无结果不能证明平台全库不存在。没有重新下载990MB，没有改任何冻结源、教师进程或GPU模型。

状态：本次有限路线核查完成，未找到全文件SHA已验证的同源镜像，不提供未经验证的高速可用承诺。保留GPL/研究限定、deployment=false。长度被旧规则筛掉的378171行不据此变成适龄/正确；如将来恢复完整源仍须新目录筛选、逐行语义/角色/历史依赖审查和2048实际编码预算，不能只过messages结构。未生成课程、未训练或学生推理。
