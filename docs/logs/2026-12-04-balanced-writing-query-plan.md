# 337份自然写作要求缺口的来源绑定计划

日期：2026-12-04。问题：全来源429父正文快照仅92条有独立审核的自然query，其余337若沿用源卡可能要求正文未兑现的角色、结果或步骤，正文通过不能替代问法匹配。

处理：新目录 `data/balanced-writing-v1/final-query-pending337-plan-v1/`，仅从冻结union-v3-final SHA `d349ce4da195049523b09ecae6638d3f959bf2a147f279309b2bd371d5136346` 取明确pending的337父ID。按其实际body_source文件/行SHA找全已审正文，并重算去空白bodySHA，无正文改写；7份本地输入分别50/50/50/50/50/50/37条，共99477字符。附grade读写适用义、genre/scope/split与真实正文回执SHA，作者和后续独立审稿须分开。

证据：`inputs.actual337.local-only.jsonl` SHA `cfe3c606317a99c04f0b0a8befdd0e2c6b6d00e3b5d95dcc8617ba500a17af56`，manifest SHA `bbdafa4684a70bbe46cd38c48ef579a08aedbffb42b2c932fbd78f75169fd51d`，每份子输入SHA在manifest。337父唯一，正文与冻结源一致；没有把native24新批自动追加旧union，没有写任何通过query、空派生金标或teacher raw。

状态：审核计划与实际全文输入已备，实际query产出0/337、独审0/337。下一步由coordinator分配小批作者→独立复核，query/body双SHA绑定，通过后再新版本账本，不改旧冻结分数。未调用GPU、未训练、未部署，未生成新正文或扩大teacher实验。本地输入沿来源署名/许可指针保留，不自动授权上传外部服务。
