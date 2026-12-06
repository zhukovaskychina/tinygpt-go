# 50份作文编辑候选的交叉全文复核

- 日期：2026-12-04（北京时间）。
- 问题：comprehensive_trainer 的 v8 后76篇中50份局部改稿仍为候选，需要独立于正文教师和编辑者的全文复核，不能凭编辑声明、哈希或机械通过自动计入合格作品。
- 原因：原生成含物理状态、角色动作、数值及科学表述问题；本次检查编辑后是否真实修复，以及有无残留。复核者为 Codex `/root/essay_scale` AI，曾编写源卡，未编教师正文或本50份修稿；不是盲审、人类或专家认证。
- 处理：逐篇读取原文、改文、完整实际源卡和逐项操作。保留文学比喻、明确虚构和日常动作省略，不把目标年级推断为叙述者年龄。未改候选、原raw或旧裁决。按成文质量与原卡字面覆盖分别记录。

## 结果

50篇全文已读：49 accept、1 minor_edit、0 reject。49篇均为G5–6完整叙事/描写习作候选；不是49份整套教学文档，更不是已证明49个跨库独立情节。50份正文非空白字符范围379–777；字数指导不代替内容裁决，两份偏长不机械判错。

待修为 `body-v8-plain-0072`：拾取时“一片枯黄的叶子”，翌晨却写“原本翠绿的色泽褪成了暖褐”，翠绿的时间指向不明确；“叶脉……刻在纸上”也混淆叶面观察与未写出的纸上拓印。裁为局部措辞/状态清晰性问题，未断言叶子一生不可能曾绿。逐字证据、偏移及建议在receipt；本审者不再编辑后自批。

0129实际朗读小诗、0131共同续一个故事等成品细节须用于最终自然题，不伪称逐字遵循原卡；0117成年志愿者叙述视角不能因读写目标六年级而判年龄矛盾。0165补故事原句和实际修订动作、0156补到门口确认、0195以明确原创小诗替换古诗、0111新增虚构电影镜头，均须标合成补写/改编，不称纯错字轻修或原稿早已正确。

## 可复核证据

- 候选：`data/balanced-writing-v1/body-batch-v8/qwen35-omp1-last76-independent-v1/editor-candidates-v2/bodies.actual50.candidate.jsonl`，SHA256 `ac66386048e0b660fc6b9906fe1250ba1cb9bf539ccea2e169f6fcd61c82c21f`。
- 真实jobs：`out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing152-completed-evidence-v1/jobs.jsonl`，SHA256 `18a6ebd436274e8b100b220244918e18cb4c918f1f043fbaceb4769b0e2c8229`。
- 真实raw同目录 `0002_writing_v8_remaining152.raw.jsonl`，SHA256 `bb4a554ac8464000f8bfc42958deca4a458b8d06c034ed15d12eb03fd2ab50cb`。
- 新输出：`data/balanced-writing-v1/body-batch-v8/comp-edited50-independent-essay-scale-v1/reviews.actual50.jsonl`，SHA256 `930acc86d2b62065b84f1a015385e418c9ff5b38ccd2f8b0dd1833394e7b44f6`。
- 机械audit SHA256 `eb55c40bc27f6b332d54dd62563f414c4ca48188019e42c150c00518d9a031b6`；含完整源、改文和复核的全文归档 SHA256 `f691df07fd08795a841f9fcb79d72510c38011c200dc6b2b607512071d5db432`。
- 实际冻结命令：`python data/balanced-writing-v1/body-batch-v8/comp-edited50-independent-essay-scale-v1/freeze_review.py`。脚本拒覆盖；第一次仅路径根索引错误未写产物，修正后成功。所有50份 source body 与实际raw逐字一致；双hash、正文hash、单次唯一替换和完整字符diff重放一致；六标签和640封存名正文任意位置均0。该程序结果不是语义证明，语义结论来自逐篇阅读全文及作者复核笔记。
- 地球仪一文仅对亚马逊大致位置查主来源：[NASA南美地形](https://science.nasa.gov/earth/earth-observatory/topography-of-south-america-3581/)、[NASA亚马逊研究介绍](https://science.nasa.gov/earth/earth-observatory/introduction-to-the-large-scale-biosphere-atmosphere-experiment-in-amazonia/)。不据此认证虚构地球仪全部图例或其他植物物种。访问范围说明另存external-fact-checks.json。

## 状态

正文局部质量部分解决，1篇待另一编辑局部修订及再次独审。自然query/阅读派生尚未审，最终分区、全库情节独立性、曝光/编码、Go单段转换与真实学生停止尚待门。所有50份同父，新作品增量0，training_ready=false、deployment=false；未调用GPU、未训练、未改worker或生产模型。本次为数据复核，无训练/推理路径改动；未重跑昂贵历史或Go全套测试。
