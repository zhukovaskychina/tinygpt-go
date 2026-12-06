# 受控声母、韵母教学候选

日期：2026-12-03（Asia/Shanghai）。

## 问题与根因

综合knowledge池需要满足每行1–2次曝光。现11052字源行加待审2119教师行仅13171行，不能在1500步、quota24时承受36,000次访问。不能靠复制问法、名字置换或算术冒充知识补足。根任务授权先核算，再采用受控5006条声母/韵母候选，不继续无限扩库。

## 处理

新建 `scripts/build_pinyin_curriculum.py`、对应测试及 `data/pinyin-balanced-candidate-v1/`。只用已独立复核字段映射的 `data/character-knowledge-v1/train.jsonl`，原来源字典不改；不读取任何eval。

- 3218个来源读音中保留2503个可无歧义作本任务的写法，每字仅两个不同目标：声母、韵母，共5006行，不额外声调或随机部首组。
- 问题给出“字典为某字列出这个读音”，明确“只分析所给拼音”。不声称该字唯一读音或现代全部可接受读法。
- 保守排除715个：零声母/y/w等447、舌尖-i132、j/q/x后u拼写ü歧义128、无/多调号8。轻声未标调者不入；n/l的显式ü保留；iu/ui/un采用小学书写形式，不擅自展开成iou/uei/uen。
- 新任务的fact_id与原 `character:字:pronunciation` 相同，两任务不是两个新知识事实。source_document_id为character:字；原字来源SHA、原事实行规范JSON SHA、所给读音和目标均保留。根任务整合旧行时需统一共享fact_id，不能把旧/新同源读音算成三个独立事实。
- 只是候选，manifest `training_ready=false`。范围来自旧模型字符词表，不是官方小学常用字表；根任务仍须抽审适龄和实际选入范围，不能为凑配额保留生僻字。

## 证据

```powershell
python -m unittest discover -s scripts -p test_build_pinyin_curriculum.py
python scripts/build_pinyin_curriculum.py
```

3项测试通过。独立验证器不调用生成器parse_reading：使用预组合带调元音映射和独立regex，重算全部候选答案和应排除字符集合；逐个回到原raw字典重查读音一致、无“另见”；实际冻结候选/排除表与验证对象逐行相等。另测nǚ/lüè、轻声/无调、y/w、零声母、舌尖-i、j/q/x、多个调号等边界。没有把来源字段映射审查称语言学或学段专家认证。

| 项目 | 值 |
|---|---:|
| 候选行 | 5006 |
| 源字/共享读音事实 | 2503 / 2503 |
| 消息内容字符 | 209477 |
| 监督token（答案+换行+EOS） | 23103 |
| 含固定persona完整编码最长 | 93 |
| 单独作为quota24池可行steps | 209–417 |
| 假设11052+2119+5006全入：总行 | 18177 |
| 假设合并池可行steps | 758–1514 |

2119教师行仍待审，上述合并只是预算算式，不是正式入训。若适龄审查减少候选，必须重算实际步数/各池子集，不锁死1500。

| 文件 | SHA256 |
|---|---|
| source character train | ff3f68e3ec1a13ff328d2345ca695fad531147724e098ca9d24e8319376a993b |
| raw word.json | 8ae3453eacc5b0f3fdfba47eac8bb686cd73914d278e8b851ae6ef81082f80e7 |
| train.candidate.jsonl | 3ec557e99af69ec84823ea778988f8bd668e4f55d6c9745ca142ce5a7f521cce |
| excluded.jsonl | 3f0155e29a3bfcca1e970d572ec3efa9dd1e31df4c2893fe7558953533f9b044 |
| builder | bae947885fc2b4fff3e8994e9dd29ccf342bfca2c551c8dfbf3397eb42918c97 |

## 状态

受控候选生成、独立字段与拼音解析oracle已完成；根任务的适龄抽审和正式源选择待做。未训练、未部署、未修改冻结旧源或任何封存评测。多任务用于已有来源读音的分析，不是新字/新事实泛化验收。
