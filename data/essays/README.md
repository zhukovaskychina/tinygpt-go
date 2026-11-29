# 小学短作文入门集

`original.txt` 是本次为教学演示原创的 16 篇短文，**由 AI 编写，不是真实学生作文，也不是从作文网站抓取的范文**。涵盖写景、写人、记事、状物。每行格式是 `题目：标题。正文：作文`，可直接被训练命令读取。

快速训练与生成：

```powershell
.\run.ps1 train -data data/essays/original.txt -context 4096 -fused -dim 32 -heads 4 -layers 2 -steps 1500 -lr 0.003 -log-every 300 -out out/essays-demo-4k.json
.\run.ps1 generate -model out/essays-demo-4k.json -prompt "题目：春天来了。正文：" -tokens 180 -temperature 0.5
```

这些样本很少，训练主要用于演示模型如何学习短文结构，容易出现背诵训练样本。不能把它当作已经具备通用作文能力的证明。

## 已核对的真实小学作文来源

北京师范大学未来教育高精尖创新中心“小学生正式考试作文数据集”：
https://aic-fe.bnu.edu.cn/cgzs/kfsj/xxszskszw/index.html

官方介绍为 8,300 余篇、一至五年级、经过脱敏的真实考试作文。公开用途为教学科研，并要求注明来源。题目与正文适合作文学习，但原始学生作文本身可能有错字、病句或较低得分，不能不经筛选就当作优秀范文。

来源致谢：本数据集来源于北京师范大学未来教育高精尖中心何克抗教授主持的“基础教育跨越式发展创新试验研究”项目，特致感谢！

原创演示集与真实学生数据的来源独立标明；不把学生代号、班级、创建时间等元数据拼入训练文本。

## 已整理的真实语料

- `bnu_train.txt`：7,315 条。
- `bnu_eval.txt`：804 条，按正文哈希留出，同正文精确去重后不跨集合。
- `bnu_short.txt`：从训练部分选取的 128 篇不超过 180 字的短文。
- `bnu.jsonl` / `bnu_manifest.json`：题目、正文、年级、来源与清洗统计；不导出学生代号等字段。

这些只做了 HTML/空白清洗、长度筛选和精确去重，未经逐篇人工检查或优秀分数筛选。默认快速训练先使用原创演示集，避免把下载真实语料误写成已经全量训练。

可用 Go 重新导入原始 XLSX：`go run ./cmd/bnu-import`。原表位于 `data/external/bnu/student.xlsx`。
