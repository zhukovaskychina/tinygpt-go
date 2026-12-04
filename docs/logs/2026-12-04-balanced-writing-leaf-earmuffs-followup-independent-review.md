# 干叶和耳罩两份跟进修稿的全文复核

- 日期：2026-12-04。
- 问题：干叶0072原comp版的叶脉位置与颜色前态含混；耳罩真实父0354/sequence335在去除无依据收纳机关后还残留“那双”量词。root另建局部跟进，需独立于新措辞作者全文复核，不能只查替换字符串。
- 原因：叶面观察与纸上印痕未分清、枯黄色与无时点翠绿色衔接含混；耳罩量词不当。不是断言叶子从未绿过，也不把文学感受当测量报告。
- 处理：两篇完整原文、上一版、当前版、真实job源卡和全部操作均读。当前两篇accept。叶脉明确在叶面，枯黄泛暖褐承接当下状态；耳罩用“副”且收起仅两边合拢，不再编金属丝缩入夹层成窄长条。未修改候选、旧裁决或正文。
- 证据：叶源 `data/balanced-writing-v1/body-batch-v8/comp50-root-leaf-followup1-v3/body0072-leaf.candidate.jsonl` SHA256 `4ba3975cafc989686ad6de9a63f1f57e562c500955bc4ca8ff9eae19e56053eb`，当前body SHA256 `69454b860dbca553a20a3b0dc826591e7c6cd3f0367072708ce44bf08de3a08f`。耳罩源 `data/balanced-writing-v1/body-batch-v9/301-350-root-followup1-v3/earmuffs-seq335.candidate.jsonl` SHA256 `4ad29f9a6d2297b2a4b8bf525635d788fea0da8784df3d682f159c79fbdd520f`，body SHA256 `e46ee4554f511dcdf332fa74e2af74e0c5b1e2876dc9b4159576e1c2f5bc63ac`。
- 新receipt：`data/balanced-writing-v1/followup-leaf-earmuffs-independent-essay-scale-v1/reviews.actual2.jsonl` SHA256 `352a9f3353f73445ffd3833dc417c1597b73f16397cf7495301868d0fc5efe88`；全源及实际diff归档 SHA256 `07e4a3adb855314e81b604b4bb3d168e5a32449d1f520e1af9cd09af24caf47d`。
- 验证：每篇实际raw=原文逐字；job/input canonical双hash、原/上版/当前bodySHA、两阶段唯一操作重放和当前完整unified diff均一致；字面证据偏移、六标签与640封存名0核过。叶candidate继承的character_diff/explicit_operations仍仅原→comp上一版，operations_from_prior记录root新增，当前full_unified_diff正确；新归档另外计算原→当前完整字符diff，未静默把旧diff当当前全量。
- 状态：2正文accept、同父新作品增量0，非2个新增独立作品。作者为AI，独立于root本次措辞和教师正文，但曾写源卡并为叶上一版审者，不称盲审或人类专家。query/分区/跨库独立/Go单段与停止仍pending，training_ready=false、deployment=false。无GPU、训练或生产代码更改；未跑无关Go/昂贵历史测试。
