# 2026-12-03 完整唐诗选本与入训清单修正

日期：2026-12-03。

问题：用户要求自然提问、完整背诵整本《唐诗三百首》。旧poetry/v1实际为随机300唐诗加其他词曲，并按篇拆分，不能证明选本齐全。核对实际上一轮188076条回放，仅作文提到“静夜思”诗名，没有全文assistant监督；目录里存在诗不等于模型学过。

根因：来源选本/实际入选与验收未对齐；旧词表还会排除生僻字。当前模型context1024和网页生成预算128字符也不能承载所有长诗的全文。

处理：固定chinese-poetry/chinese-poetry commit b8594f81a89752241442f2ce267d6f66f96704ee的蒙学/tangshisanbaishou.json（所选版本320篇），保存全部原文、OpenCC转换表和许可证；新增scripts/build_tang300_course.py及测试，产出data/tang300-complete-v1。320篇全部进入train，4种自然全文问法共1280行；保留作者/篇目/体裁/原始段落及版本记录。同名李商隐《隋宫》按体裁区分。57篇70条原编辑异文注与正文分离并保留；《静夜思》显式规范第一段末标点。1个标题含省略符待版本校对，不声称学术定本。

证据：原文SHA256为8423b65d938d0327e369972e790549b42609fa7ac4a2a72df59f4cb5a49c08f8；train.jsonl SHA256为d556d8b07998a4eefe2558a270ee4464a12793b51a5192e4d860acaa9f096fda。覆盖、逐篇清单、输出SHA和转换表SHA见manifest.json/coverage.csv/poems.jsonl。python -m unittest discover -s scripts -p test_build_tang300_course.py，5/5通过；父代理独立核查320个poem_id、1280行完整正文与answer一致、自然问题及《静夜思》正文。

兼容缺口：相对run1旧词表仍有439个课程新字符（正文407）；不能删诗或跳字，后续需追加词表并初始化。最长完整编码含persona/问答标记/BOS/EOS为1039，5行超过1024，故后续context至少2048。网页max_completion_tokens128也须在正式支持长诗时一并处理。本阶段未修改模型/网页或宣布可背诵。

验收：eval.recitation.jsonl逐篇新问法320题，明确是已训练文本的记忆/指令验收，不能叫未见诗歌泛化。未来须逐篇全文、逐字与停止记录，不能只测几首熟诗。

状态：固定选本全量数据和清单已完成，版本文字校对/词表与上下文集成/背诵能力未完成；training_ready=false、deployment=false，没有启动训练。
