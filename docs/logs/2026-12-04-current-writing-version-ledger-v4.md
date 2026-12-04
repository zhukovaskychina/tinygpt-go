# 当前作文版本账本v4增量整合

日期：2026-12-04。
问题：已完成v12后98和v13前96局部题文复核，需合入当前版本，区分问答、父作品和完整习作。
处理：increment_writing_ledger_v4.py以前一v3精确SHA为基底，新增194个零重叠source-parent IDs，未改旧1939原messages或历史冻结账本。v13使用题名元数据勘误v2，而非v1。
结果：3586父、3919唯一QA；原正文1725059字符，实际消息1924429字符。G1–6=764/661/628/591/561/380，未知1。1939旧源范围未知、275短写话、1352声明完整scope、20片段，高年级声明完整scope1115（含文书，非完整长作文/质量/全局情节独立重新认证）。至少仍缺2414父和1885高年级声明完整scope，全球相似分组后可能更多。
成品目录data/balanced-writing-v1/current-writing-version-ledger-v4/，parents SHA 85220281a8c2f5675d3159f9107f14654f8ba5da8ea7f177c8ec9b57699eb378；rows 0bd668ca7b32f58712926b3f89fb5140d1aff5649efb7ba1ba9a7dfb7bb44af3。构建时消息六标记/CRLF/替换符/封存640实体/精确QA重复0；同Q异文原3组不抹去，最终来源合组和冲突处理pending。
证据：上述构建实际执行通过；root另外逐3919条回读消息canonical/query/assistant hash及父正文一致，按直接source文件SHA/line/canonical row readback，继承此前源审批，不重复全文阅读。此readback不是最终学生编码或新语义认证。
状态：本增量机械整合完成；v13后100/v14仍未合，最终分组/编码/停止/比例曝光与学生训练未完成。training_ready=false、deployment=false，无生产代码/权重修改。
