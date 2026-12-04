# v9 第四批322、400改题独立复核

日期：2026-12-04（Asia/Shanghai）。

## 问题与处理

第四93题文原审有322、400两处需改问题。root实际重读两篇全文后，只把322题名改边整理包装纸边哼歌，把400改想向明天借一小时；正文、父、年级、体裁、scope均不变。本次又逐篇完整读新问题和正文，两项均接受新题文配对。322实际卷包装纸、哼自编调并教节奏，动作吻合；400请求被拒、最后不挪时间只改今日/明日计划，新题为愿望不再预设已借成功。未再次认证已批准的正文、未编辑题或正文。

## 证据与验证

输入：`data/balanced-writing-v1/body-batch-v9/fourth100-natural-query-followup2-v1/pairs.actual2.candidate.jsonl`，SHA256 `372b9b0f66d865db9dd201f73beed72a1a22c85d0355793b80a61c0b2928377b`。

输出：`data/balanced-writing-v1/body-batch-v9/fourth100-natural-query-followup2-independent-v1/`。

- `reviews.actual2.jsonl` SHA256 `898d6571e434e72daaa8b26d6562eafc4495411a6a95319653924bfbc85280a0`。
- `summary.actual2.json` SHA256 `b49a7517c99b258a8061e467f4b8f0d7d6efe1850ed61412172eaf498b97046d`。
- `artifact-index.json` SHA256 `697f6a82ed707cdef76a35245f4bf6be217f9e03f10bffe0715130bdd402fe46`。

执行：`python scripts/review_writing_v9_fourth_query_followup2.py`。实际核input与旧93收据SHA、旧candidate SHA和完整旧行、新旧问题SHA、正文逐字不动、raw/derived SHA和messages角色、父/grade/genre/scope、逐字证据偏移、六标签零，以及原有正文批准文件/行/规范行SHA和准确body。两篇正文作者均非本代理，但本次只颁新题文配对结论，不增加正文批准份数。

## 状态

2A/0minor/0reject，零新父，全部`training_ready=false`、`deployment=false`。可由root按旧91A+新2A严格版本替换合并，仍为原93父，不是95新作品。不等于Go编码、严格停止、全局去重/独立作品、split/曝光/预算或学生综合能力通过。无GPU、模型加载、训练、部署、提交或冻结源修改，非专家/盲测/学生评测。

## root合并当前93题文版本
root实际阅读全文后只改322/400题目，独立随访2A收据SHA898d6571e434e72daaa8b26d6562eafc4495411a6a95319653924bfbc85280a0到位后，以91原题文+2随访合并93父。out/balanced-course-training-20261203/finalize_v9_fourth_pairs93.py 首次因随访收据字段名不同而中止在内存断言处，未写成品；明确兼容actual_entire_question_and_body_read/body_raw_sha256且继续严格验证完整配对深相等后通过。最终data/balanced-writing-v1/body-batch-v9/fourth100-natural-query93-reviewed-v3/pairs.actual93.content-and-query-reviewed.jsonl SHAb5d938614809dd651f3562750df679c3064e104c9c27fd05b8a5c8f634e01d35。正文零改、34075原文字符、93唯一题、六标记0。training_ready=false；无全局去重/拆分/编码/曝光通过声明。
