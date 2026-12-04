# 实际编写337篇正文的双自然写作请求

日期：2026-12-04，Asia/Shanghai。问题：仅有pending337计划不能提供可审核的实际query；原卡可能要求成文未兑现情节，且若所有提示给完故事剧情，难以代表自然开放写作。

处理：按冻结输入 `final-query-pending337-plan-v1/inputs.actual337.local-only.jsonl` SHA `cfe3c606317a99c04f0b0a8befdd0e2c6b6d00e3b5d95dcc8617ba500a17af56`，essay_scale逐篇完整读337个实际正文（99477去空白字符），实际写出337×2问法：开放题目/文种请求、含1–2项核心场景要求的细问。全部正文只读，父ID、原grade/genre/scope不改，既有92已审query不重写，native24新批不擅加。每50篇（末37）落新文件并向coordinator报告真实SHA，无GPU。

337父、674问法均实际存在，query_review_pass=false，作者没有批准自己所写query。泛问只给题目/文种，允许不同合法成文，不把合法不同答案说成确定事实冲突。细问只用已读实际正文情境与逐字依据，不把将来查资料、下次练习当已完成；题文全文匹配仍由独立审稿者判断，quote存在及SHA不是语义认证。元grade是适用读写年级，不作为故事人物年龄。

源74低年级短写话、204完整叙事/描写、33实用文书、6幻想故事、20片段，问法相应请求几句话/作文/片段/文书用途。文书按实际成文请求留言、邀请话语、情况说明、方法说明、会议小结等；缺正式落款的稿不硬要求“完整书信”。`requested_output_form`是新拟教学用途，源scope未修改、最终仍须独审。

七批v1输出保留在 `data/balanced-writing-v1/final-query-authoring337-v1/`。编写证据时59、246两处误把邻近词并入quote，程序逐字核验拒绝，已按实际原文修正后才生成对应批；未改正文绕门。最终新目录 `data/balanced-writing-v1/final-query-authoring337-final-v2/` 将部分应用文泛问进一步收紧到题目/文种，另消除195“短信”歧义，共30处query实际before/after留档，不覆盖v1已报告SHA。

证据：主337文件SHA `d37e623620f2915bf665a5b817a000edddd6cd4083b251841c3a04790cd7fa9c`；674平铺query文件SHA `37fb8789a464390f41b73cdedb083d96cb70cf8621d40c90fd49f593eda4c752`；manifest SHA `70c00b5c27dab74840d34d27cc7ad62dd91ce911bb3a88093a4f41717bd15056`。泛问平均18.21/最大26字符，细问平均32.74/最大43字符（含标点），没有把全文剧情作为长用户提示。重复query组3、同题目组4，仅报告保全674问法/337父，不删作品、不改packer策略、不冻结选用比例。

全337 source文件/行/bodySHA实际重核（11份正文来源文件），完整source输入与实际query保留；674 querySHA、逐字quote偏移、父唯一及每父两问法通过机械审计；正文与query六marker任意位置0、640留出名字0。`verify_frozen_queries.py`可只读复核这些证据，不能自动批准题文语义。7份带全文的独立review输入各50/末37篇，SHA见manifest，可交root或comprehensive_trainer逐篇正文对query审核。

状态：实际query候选产出674/674，独立query通过0/674，选入训练0；正文改动0、新作品增量0、teacher job0/GPU0，未训练/未部署/未改生产模型或编码/packer。6000独立train、3000高年级完整习作、最终分区/曝光/Go单段停止门没有因此达成。下一步是其他AI独立审两问法，不以候选数量宣称可训。
