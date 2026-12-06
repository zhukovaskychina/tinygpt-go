日期：2026-12-04

问题：用户取消逐篇内容审计，需以v5为只读底稿，直接机械纳入已有真实蒸馏原稿，保同父版本与old/new来源计数。

根因：旧流程将内容待审/hold作为生成数量门；新用户覆盖合同明确取消。自然Q预生成冻结记录的actual_body_sha256=null属真实时间顺序，不可误当缺来源。初版v1错误要求该字段有body SHA而隔离333，作为诊断保留；v2以实际paired row+同parent/card SHA+源job/raw/Q和完整proposed_messages精确绑定，未改任何源/Q/正文。

处理：新增scripts/build_writing_mechanical_admission.py；产物data/balanced-writing-v1/current-writing-mechanical-admission-ledger-v2；仅显式删除教师raw LF作为单段适配，其余字节对应UTF8文本不改。保留v5所有父/QA canonical对象，新增333父，其中v14全200、v15首100和早期配对未选33。未纳未执行卡、无Q body-only、旧8119或同父不同稿。

证据：v5 parents SHA803d2807e1c43505e1c5834c8995bd2fe12b016710b3c628b3b03a8ed948d952，rows SHA2758532fbd491c4d055aa311101b62ed1b51369aff1deef1402b911b55501632；新parents SHA9df09f4687c83fabe04398fa48ff9472b520c002d636b21b210c8db8c0af839c，新rows SHA4127005f39addf71372ea5d212a45c996f3aa19708e3fffe009423ac1e40dd9c。summary记录全部源文件和产物SHA，independent-mechanical-readback.json重新核实际源/raw/Q/父/EOS/adapter/视图canonical及未变基底。LF-only保空格/CR拒绝小夹具通过，输出已存在目录拒绝覆盖。

结果：4014父/4347QA，old1939父/1939QA为精确原messages，new2075父/2408QA；0unknown（new仅当前新目标来源分类，不证明init曝光）；新增0机械隔离、0精确/去空白正文重复，六标签/held640/CRLF单段/替换符0。3同Q异答组为现存不同作品曝光记录，不计新增。总raw字符1947875，实际QA内容字符2158127，assistant曝光字符2031730。声明高年级完整scope1541，不作独立质量认证。新正文质量标teacher-distilled-not-independently-content-audited；既有历史内容裁决不作准入门。仅机械元数据连接68新增父的100条精确历史raw收据，不补写评价。

状态：当前本地已有配对成品机械整合完成，v15后100待主任务collect后增量。最终冻结tokenizer/OOV/实际编码长度/来源分组拆分/曝光仍待打包器，估算只用Q+body+9边界+128persona<=2048，不静默截断。所有ready/deployment=false。无内容审稿/润色/抽样/教师judge/GPU/学生训练；数据任务未改生产路径，无需Go测试。
