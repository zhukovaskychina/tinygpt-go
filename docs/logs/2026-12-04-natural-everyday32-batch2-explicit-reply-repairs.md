# 日常32原始真实rolling后的显式回复修正

日期：2026-12-04。

问题与原始证据：独立完整读取192轮后，原始内容174/192、严格169/192；整段内容19/32、严格15/32。原始summary SHA `d0a930c03f54ac27c7c0ee2039ea112df974ee9adc00e669eba40cdb192a5f08`；原始raw SHA `27c97db84b7449613596d346e7ac39331a5ef851b955a695e9b7c5b96f09f4d6`。失败包括角色倒置、将猜想转为用户事实、最新更新丢失、未交付指定输出。原始192 EOS不能替代内容判断。

处理：root实际读17个严格未全对场景的完整原用户/回复链102轮，显式编辑39条回复，用户消息不改。既修原18实质与5独立边界失败，也对附近影响状态的弱问题作有限澄清；39次编辑不代表原39次失败。15个原严格全对场景不重审。27T8原说话者歧义不武断判错；新target明确由用户说给同桌。全部原消息、逐项before/after/SHA、完整diff、来源与原始评分保留。

产物：`data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1/root-editorial-failed17-v1/dialogues.actual17.edited-candidate.jsonl` SHA **`bcdb7c5f32bdd442d6a2fa34f6da9cf28978aed8aa1b331f4b6008d6ded18d6e`**。helper `python out/balanced-course-training-20261203/edit_natural_everyday32_failed17.py`实际执行成功；17源场景仍为同17个世界，无新增场景、无重跑教师或把金标注入原rolling。六任务标记/封存640实体命中0。

14T6用户要求两行，当前修正文保留真正换行，不能静默flatten后宣称严格请求满足。最终Go newline-stop输入合同需单独隔离或明确解决，该场景serialization pending。其他原多段回复同样保raw，不以内容审查冒充编码或停止通过。

状态：部分解决，显式修正候选等待非编辑者完整当前多轮复核；root同时是源用户作者，不能自批最终对话。原始真实生成174/192等数字保持不变，修正历史没有重新由教师运行。最终codec/停止/拆分/曝光、学生能力未验收，training_ready=false、deployment=false。无生产运行代码变更或学生训练；steps/epoch/init不适用。

## 非作者复核与当前32/单段候选31合并

comprehensive实际读完整17当前102轮及39处改动，内容/最新状态/回应语用接受。独立收据v2 SHA `d63daf9f353a5eb60ecfc7f8f8efd919fd02b724d8a09544b97f6aa1d6ab3bbf`；v1保留，v2只将14T5“说明两行写法”限定为展示备注而非必须当场交最终两行的硬失败，没有重读102轮或重修正文。14T6真正两行保留，整场14 serialization hold。原始32评分不改，未重新生成。

完整当前32内容版`current32-content-and-selected31-adapter-v1/current32.raw-content-reviewed.jsonl` SHA `29dffb1c4a800c2c3730ff83b73c6248f0cc9b23f1f440ccf24713aab64c3c49`；其中原15及编辑16合成31条显式仅去换行的候选`selected31.single-paragraph-dialogues.jsonl` SHA **`d84b5cc5e057e7be1b9c41fec2f0aa22024bcd274de962bfd5d1c56ec9a0deda`**，186assistant轮/13968实际消息字符/9场适配改变换行，六标签/CRLF/替换符/640命中及精确重复均0。

全部原已审raw消息及SHA、准确内容批准收据、source-world与原生成链另存，适配消息不冒称原teacher实际历史，编辑后历史也未由教师重跑。场景14不静默flatten入单段候选。helper `merge_natural_everyday32_current31.py`实际执行。状态：本批内容修正与可继续编码的31候选整合完成；最终学生编码/停止、全局分组、实际历史因果消融和曝光仍pending，非学生通过。
