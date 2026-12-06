# 小学拼音基础缺项有限补充

日期：2026-12-03。

问题：旧pinyin5006因保守解析排除715源事实，含y/w、零声母、jqx省点、舌尖i等基础内容，不能说5006已补齐。亦不能直接恢复所有争议拆分或同音字重复灌量。

根因：旧任务只支持不含争议的21辅音声母/书面韵母拆分，缺教学单位与省点规则；字音学习是记忆任务，不能混作数学/推理规则泛化。实际小学教材版本也有变化，人教社2025研究第2页称2024修订已明确21声母并单列y/w，所以23不应作为唯一当前规范。

处理：新data/pinyin-foundation-pilot-v1，research-notes.md及primary-source-fetch.json保primary条件/来源与限制，原pinyin-balanced-candidate-v1冻结不改。新脚本build_pinyin_foundation_pilot.py+test_pinyin_foundation_pilot.py只造69有限候选，当前candidates-v2加入全部显式答案位span；v1作为此前无span过程产物留存，不重复选。32整体认读（16正16反）、24省点u/ü辨识（16正8反）、8未写声母音节、5自成音节拼写，不强拆y/w/舌尖i，不教错误正式jü拼写。源rowSHA、fact、规则组与目标逐行保留；60字音父事实重复使用，不说69新字音事实。旧715仅触及43，672未覆盖，基础体系未补齐。

证据：candidates-v2/train.candidate.jsonl SHA93f92b90d0fa1d24b56a9416fcd4524ac8518dcd58b4b0d2a2e1ba49372af04a；builder c90ad8d2cce592a76ad8fd9af503b1570d1c21b53ca693aa87b2de39b8a30a05；tests ba7cb272761bdb27fdeb9909ffb7b8255205c554cb1cdd625a0d1a3effe227b2。2实质tests通过，真实69逐行独立重算、mutation失败、source SHA核验及真实encoder最长94inputs/569监督tokens通过。旧5006 SHA仍3ec557e99af69ec84823ea778988f8bd668e4f55d6c9745ca142ce5a7f521cce。MOE官方方案页GET403如实记；实际条件交叉读香港教育局2024官方方案教学材料第13/22/32/39/40页、小学拼音材料第13–15页，均下载SHA；人教社修订研究材料亦归档，没有伪称教育部全文抓取成功。

状态：有限研究提示/样例候选已落盘供root交叉；training_ready=false/deployment=false，未专家认证，未正式选入，无GPU/学生或教师推理/训练。不能宣称儿童发音、听辨、所有声韵调、轻声/变调/多音字和多轮对话能力已经达标。
