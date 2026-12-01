# 2026-11-30 L0 自然名词数据交付

## 日期

2026-11-30

## 问题

上一版所有实体都写成 `X球`，`球` 是固定锚点；copy-expand 的结果显示：已见名字的两名拼接
99.4%，全新名字 0%，数字 4 位以上基本 0%。需要一份自然名词数据，回答“为什么都是球”以及
“换成花鸟鱼虫/飞禽走兽会不会更容易识别”。

这份数据是控制实验，不是修复：当前瓶颈是新 token 复制和长序列复制，自然名词很可能更难。

## 处理

新增：

- `scripts/prepare_l0_natural_nouns.py`
- `scripts/verify_l0_natural_nouns.py`
- `data/l0-natural-nouns/v1/`（新目录，不覆盖 copy-expand）

名词池：50 训练（5 类 ×10）+ 20 留出（每类 4），全部 2–3 字、所有字在 4,161 词表内、
无包含关系、无 `球/比/大/和`。

两种风格，必须分开训练：

| 风格 | t01 例子 |
|---|---|
| `bare` | `梅花比麻雀大。` |
| `suffix` | `梅花球比麻雀球大。` |

任务：`t00` 纯复制、`t01` 实体抽取、`t02` 关系方向；`category/t05` 是独立的
花/鸟/鱼/虫/兽类别探针，不混进 `train-all`。

生成中修掉两个真实问题：

1. `大象`/`大雁` 含模板字“大”，会让 `X比Y大` 解析歧义；换成 `犀牛`/`翠鸟`。
2. manifest 的 `rows` 键少了 `.jsonl`，核验器报 KeyError；统一为与 `files` 相同的键。

## 证据

```powershell
python -I scripts/prepare_l0_natural_nouns.py
python -I scripts/verify_l0_natural_nouns.py
```

核验器 **PASS**：答案复算、风格/类别/词表、名词包含关系、train/dev 实体对不重叠、
题面泄漏、组内配对、合并视图 ID、manifest SHA/行数。

每套风格行数：

| 文件 | train | dev-same | dev-new |
|---|---:|---:|---:|
| t00 | 2,000 | 400 | 400 |
| t01 | 1,600 | 400 | 380 |
| t02 | 1,600 | 400 | 380 |
| train-all | 5,200 | — | — |
| dev-all | — | 1,200 | 1,160 |

`category/t05`：train 50、dev-seen 50（拟合检查）、dev-new 20。

manifest SHA256：`a99492687460cd96807d20f46ccc9f4bdf96d81cde966dec625d193237ea6a4c`

留出名词里只有 **3/20** 的字符全在训练名词里出现过（甲鱼、黄花鱼、黄牛）；其余 17 个
至少含一个新字。所以 `dev-new` 主要是“新字符”，不是干净的“已见字符新名词”对照。

样例：

```text
bare  Q: 鳗鱼比蜜蜂大。这句话里比较的是哪两个？
      A: 鳗鱼和蜜蜂
suffix Q: 鳗鱼球比蜜蜂球大。这句话里比较的是哪两个？
      A: 鳗鱼球和蜜蜂球
t05   Q: 梅花属于哪一类？花、鸟、鱼、虫、兽。
      A: 花
```

## 训练口径（尚未执行）

| 项 | 值 |
|---|---|
| 数据 | 每套 `data/l0-natural-nouns/v1/{bare,suffix}/train-all.jsonl`（5,200 行） |
| 建议步数 | 5,000–10,000；5,000×128÷5,200 ≈ 123 epoch |
| batch / lr / seed | 128 / 0.0003 / 42 |
| 初始化 | `weights/tinygpt-base-v2-f64.tgpt` |
| 输出 | `out/l0-natural-nouns-bare/`、`out/l0-natural-nouns-suffix/` |
| 本机 | 不跑训练 |
| 类别任务 | `category/t05-*` 单独训练/评测，不混进 copy 训练 |

## 状态

**数据已交付并核验；未训练；推理能力未验证。**

下一步：`bare` 与 `suffix` 各训一次，比较 t00/t01/t02 的 `dev-same` 与 `dev-new`；
`dev-new` 先报整体，再单列 3 个全已见字符名词和 17 个含新字名词。类别任务单列，
`t05-dev-new` 为 0 只能说明类别语义没有泛化，不能说明“不会识别自然词”。
