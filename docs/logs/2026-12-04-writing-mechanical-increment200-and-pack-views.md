日期：2026-12-04

问题：按用户机械准入覆盖合同，在v2只读账本上纳入v15后100与v16首100真实成品，并提供B打包old/new分文件；禁止内容审稿、校字、修订、抽样或GPU操作。

处理：复用scripts/build_writing_mechanical_admission.py的--base/--paired机制，新建current-writing-mechanical-admission-ledger-v3；新增scripts/split_writing_pack_source_views.py，只分流不改QA行。actual_body_sha256冻结时null继续由外层真实paired/raw+同父/card/job/Q完整绑定，不恢复错误前置门。所有产物拒绝覆盖。

证据：v15后100 paired SHA00343400844709ded6dc35ed0aa03611fc70d225f835820d7efca39d494e9fc8；v16首100 paired SHA1f434e5c13bb54aef55639fc6f75c8022698c1823e0b762003d9230a9e217796。新增200全部实际EOS与strict-int observed/effective停止匹配，原raw/job/input/Q/card/父及SHA精确绑定；只删LF适配，无静默截断。独立机械readback再次读取全部200来源并核Q/raw/EOS/adapter、v2前4014父/4347QA canonical未改、全部产物SHA、old/new视图行与父绑定、精确/去空白正文去重。

结果：4214父/4547QA，新增200，0机械隔离，0新增精确/去空白正文重复；六labels/held640/CRLF单段/替换符检查通过。old1939父/1939QA精确原messages；new2275父/2608QA，来源分类不等init曝光。高年级声明完整scope1741，仅源任务声明不作质量认证。总原正文2050063字符，实际QA内容2265389字符，assistant曝光2132205字符。原3同Q异答组仅曝光披露，不改已选版本。

产物：data/balanced-writing-v1/current-writing-mechanical-admission-ledger-v3。parents.selected.actual.jsonl SHA09e0338050bd454a9735d34e8bf86073fc8c6fce99a6f1ea0c1b7fe08218f7a1；rows.current-candidates.actual.jsonl SHAc652ffe72c2516697a913f65e51d983d69c109c1577069549f3895fe67102698。

打包输入：同目录pack-source-views-v1/old.actual1939.qa.jsonl SHA669cdfaf8393bb3d1422222ba9bb502601f95f0697ea0da8931072f50e925d84；new.actual2608.qa.jsonl SHA3dfc742aa46094c7ce33a6766558fd03319a09f53105da2b79e1a0d13e3e9fd4。对应bindings文件逐行记录pack行号/ledger行号/row canonical SHA/messages SHA/父canonical SHA/原来源/group key。完整manifest记录全部SHA，视图QA对象与账本完全相同，不添加隐藏问题、不增加作品。

状态：该200增量及可打包视图机械完成。新稿标teacher-distilled-not-independently-content-audited；最终冻结tokenizer/OOV/编码长度、分组拆分、曝光和训练由主任务处理，ready/deployment均false。v16后100/后续v17尚未纳入本版本。无内容审稿或改文、教师judge/GPU/学生训练，未修改生产路径，未运行Go测试。
