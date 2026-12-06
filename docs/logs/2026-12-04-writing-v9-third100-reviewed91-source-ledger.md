# 2026-12-04 第三批 100 当前 91 正文源身份选择账本

问题：第三批 sequence 201–300 已有分作者全文审稿与局部编辑，需明确每个父当前选择哪份正文，避免误选旧版本、编辑者自批或把重复版本增加为新作品。

根因：30 原文由 comprehensive 接受、19 comprehensive 编辑 v2 后由 root 独审接受、18 原文由 root 接受、24 root 编辑后由 comprehensive 独审接受，四类收据 schema 不同。不能仅凭文件存在或正文旧 A 拼接。

处理：新脚本 `scripts/freeze_writing_v9_third100_body91.py` 按精确收据 SHA 和 decision 选择 30+19+18+24，绑定原输入行、真实 raw/job 文件、job SHA、所选正文文件 SHA/行号、正文 SHA、独立批准收据 SHA/行号/规范行 SHA。未写正文或自然问题，未新判断 root 的原 18 篇正文。

证据：

- 30 原文审稿 SHA256 `fce077ec5403cd65e148004656e02afa66c5aa4535641818d7aa089baf58bb55`。
- 19 编辑 v2 的 root 独审 SHA256 `5a8de5243610ae84b2911ed1c8b7b0212516dc7f91ed74bbb209f044b02d743c`；实际候选 SHA256 `195edc6f767b846c50b8f4388906704c152dabf46c2233b9250ca55663f5211c`。本编译者是这 19 篇编辑，批准仅引用非编辑者 root 收据，绝非自批。
- 后 50 原 root 审稿 SHA256 `cbe35fd1aeb7ba2dc7196fec7c20958eacb9f09188069fea7ae6a0cde8ded958`；24 root 编辑的 comprehensive 独审 SHA256 `6f4716e23df2a9014315b358ca2803d902a2ca6ae412a6ed70c7352318632c94`。
- 输出 `data/balanced-writing-v1/body-batch-v9/third100-body-content-reviewed91-v1/parents.actual91.content-reviewed.jsonl` SHA256 `2342ac7abbe7a110c27ecd463001fc77926af9bc6f4c4640014af71d09040bd2`；manifest SHA256 `acef7d3ad31301a26206183c0b4bc52489627821f5c5908ddd94795d39f2ae6c`。
- 执行 `python scripts/freeze_writing_v9_third100_body91.py`，91 个 sequence/父均唯一，排除 9 个原隔离父；正文 SHA、原 raw/job SHA、两种实际编辑 schema 的完整操作链重放通过。第一次因误假定自身候选也是 `body_raw` 字段而在输出目录创建前失败；改为按实际 `body_before_raw/body_after_raw` 与 offset 操作重放，未覆盖任何冻结产物。

状态：源身份编译完成，0 新父、0 新正文、0 新问题、无 GPU/模型操作。这里是已引用正文审稿的选择账本，不是新一次独立内容复审，也不是专家认证、独立情节数或最终可训认证。`training_ready=false`、`deployment=false`；query、全局去重、最终 Go 编码与停止、正式 split/预算仍待门检。
