# 2026-12-02 · 3–9 跳的方向反事实与旧换尾对照

旧深度包的未知题可以完全用无向连通性判断。对 3 至 9 跳逐档从打印文本重建图，每档训练 12,288 行、拟合监控 4,800 行、开放 216,000 行。每档 72,000 个开放未知的端点都不连通，144,000 个开放可证查询的无向最短距离都恰好等于该跳数。训练和拟合监控逐题也满足这一规则。无向连通性本身只能区分可证与未知，要区分是与否还需额外信息。

## 补充场景与计分

新包每档含 256 个训练场景、100 个从实际训练文件逐字节抽取的拟合场景、2,000 个独立开放场景。每个开放场景取同位置、同字数的熟名和公开生名两套，不能把它们当作 4,000 个独立图。每个名字条件一场 48 问，覆盖六个查询、原始及完整换名、四个世界。每一世界两是、两否、两未知。七档合计 86,016 个训练对话和 14,000 个独立开放实例。原换尾包及其额外嵌套名测试均保留。

每场有五条等长路径。把其中一条路径**内部**的连续一段反向，另一条路径对消变化。原先可证的查询现在无法确定，另一对原先无法确定的端点出现完整证明。一个查询保持可证。另一个稳定世界只交换两条无关链的内部方向，最后再做语义等价的事实换序和大小倒写。所有查询端点始终出现，三类回答的无向最短距离全部等于 h。可证方向的有向最短距离也等于 h。每次阻断都在链内部形成一个分叉点和一个汇合点。

以三跳为例，`甲 > 乙 > 丙 > 丁` 能证明甲大于丁。只把中间关系反过来，得到 `甲 > 乙 < 丙 > 丁`，甲和丁仍相隔三条无向边，首尾事实也相同，二者的大小已经无法确定。

基准、增断和稳定世界之间，同一条打印事实左右名字、名字位置、查询、大小比较词总数、所有节点的联合入出度直方图均相同。每个查询端点的**全部直接有向邻接事实**也相同。事实顺序与比较词按场景随机化。单次干预包含互相对消的多处方向改变。

| 跳数 | 新训练中出现的不同名字 | 开放使用的不同生名 | 最长开放用户问题（字符） | 最长训练输入（实际模型 token） |
|---|---:|---:|---:|---:|
| 3 | 3,329 | 14,371 | 301 | 355 |
| 4 | 3,465 | 14,405 | 356 | 410 |
| 5 | 3,526 | 14,420 | 411 | 465 |
| 6 | 3,566 | 14,420 | 466 | 520 |
| 7 | 3,631 | 14,424 | 521 | 575 |
| 8 | 3,639 | 14,424 | 576 | 630 |
| 9 | 3,664 | 14,424 | 631 | 685 |

## 同场捷径上限

下表允许在每场看完金标后，为该特征的每个不同取值选择最有利的答案，所得是可区分度上界。各跳数的实测上界一致。

| 面板与可见信息 | 每场最多答对 | 改变金标的 16 问 | 整场可能全对 |
|---|---:|---:|---:|
| 新方向题，只看无向距离 | 16/48 | 8/16 | 否 |
| 新方向题，知道有序的实名无向事实、查询、端点所有直接有向邻接、全图度数和比较词总数 | 40/48 | 8/16 | 否 |
| 新方向题，知道各比较词的确切顺序及实名查询 | 48/48 | 16/16 | 是 |
| 原换尾题，知道各比较词的确切顺序及实名查询 | 40/48 | 8/16 | 否 |

新方向包里只改箭头，有序比较词随之变化。在允许每场记忆时，这串词可把世界区分开。原换尾包里交换名字后，比较词顺序保持，能针对这种情况提供对照。两包必须在同一权重、相同生成预算下分别看 `all48`、增断核心 `all16_changed`、按熟/生名的严格正确率、实际停止和答案位条件 CE。直接平均两包会掩盖只通过其中一项的情况。两个包的场景独立，跨包逐题差值没有配对意义。

## 隔离、复查与实物

- 训练名取自已打开、已进入 K-v2 训练源的多字身份。训练对全部 47,354 个既有受保护多字名字作正文子串检查，命中 0。保留名三字前缀构造规则在所有新训练消息中命中 0，未读取私人文件。
- 生名取自旧深度库存，在其登记的 21 份历史训练输入及新增 12 份训练文件上核对。新增 12 份文件中原公开生名命中 0。公开保留构造规则另剔除 7 个词。七档实际共使用 14,424 个公开生名，它们在新训练消息中的字面命中也为 0。快速排除清单位于 `out/depth-course-direction-20261202-v1/opened-novel-names.txt`，SHA256 为 `093e27f5c454e70f80d1158684e2671bf3674e40754bb2800d17df0e87de6f19`。后续训练可继续排除旧库存的全部 14,431 个公开生名。
- 新数据有 59,584 个不同的实体名单，均未与旧包的 66,584 个名单重合。新训练、开放实例以及所有换名视图也没有共用完整名单。七档共 **1,463,616** 个实际渲染问答均从打印事实重建路径与金标，包括 33,600 个逐字重合的拟合监控回答。普通 `Corpus` 使用 G6k 的词表、persona、回答和停止掩码实际读完七份训练源；每档 12,288 行、5,120 个可供现有采样器读取的二或三行对照组。
- 数据目录为 `data/reasoning-diagnostics/depth-interior-direction-v1/`，manifest SHA256 为 `8813c349e3983a6e01e71e7467c3fdf3c27fa59a20b885fc9ea5bbe8308addfd`。旧无向复算、方向审计、原语料排除及比较词上限分别在 `out/depth-course-direction-20261202-v1/{old-shortcut.json,audit.json,exposure-and-order.json}`，对应 SHA256 为 `bca64f0e2952a401b63808edc7f1e75d0975a10aac30c39c2b0c95882710a803`、`d4aaeea5e6b756e4364bfc5845e8f96f22d14814a394cd403531ac6dc9070a14`、`df541c6cb54092f6ba79f335ed963d94cadf502650e9dc1cc8b15559310991a2`。
- 新包 `out/depth-course-direction-20261202-v1/release/depth-interior-direction-3to9.tar.xz` 为 18,856,740 字节，SHA256 为 `da83b93543c92ce76f29b444316edf484ffe0a854904919ef1010cefdd825bc9`。34 个成员全部经压缩后回读核对。新旧两包使用字节相同的评分器 `6fcbd78eb3e433422ca151ed2016b2fb4731fd9201fb479ec855e7d98f6d25b4`、persona、GPT 和贪心解码器。新包渲染器 SHA256 为 `fbf99312358d6aa3194ed17c3b9ed8272d89767ccdb9db689060e9ae64e74d08`。
- `scripts/prepare_depth_directions.py` 已在另一个空目录重新生成全部 22 个输入文件，SHA256 与正式输入逐项相同。核验票据保存在 `out/depth-course-direction-20261202-v1/reproduction.json`。原语料捷径、生成、打印图核验及语料排除的可复现入口如下。

```powershell
$old = 'data/reasoning-diagnostics/depth-course-3to9-v2'
$new = 'out/rebuilt-depth-direction'
python scripts/check_depth_weak_shortcut.py --pack $old --out out/rebuilt-prior-shortcut.json
python scripts/prepare_depth_directions.py --prior-audit out/rebuilt-prior-shortcut.json --out $new
python scripts/audit_depth_directions.py --pack $new --out out/rebuilt-direction-audit.json
python scripts/check_depth_direction_exposure.py --pack $new --out out/rebuilt-direction-isolation.json
```

两个包解压后，可将每个包自带的 `eval_depth_course.py` 指向各自的 `--pack`，分目录保留结果。示例比较同一权重的三跳熟名和生名。正式评测需去掉 `--limit-scenes` 的前缀限制。

```sh
for d in old direction; do
  python -u "$d/eval_depth_course.py" --pack "$d" --tools "$d/tools" --persona "$d/persona.json" --model "$MODEL" --depth 3 --split open --cohorts familiar public_novel --device cuda --batch-size 8 --tokens 32 --out "results-$d"
done
python direction/compare_depth_orientation_scores.py --old results-old --direction results-direction --out h3-comparison.json
```

另用实际 G6k 权重 `f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72` 在本机 CPU 跑通三跳和九跳的新旧原生评分器，各取一个开放场景的熟名、生名两组，共 384 条自由生成。两份对照报告 `smoke-compare-h3.json` 和 `smoke-compare-h9.json` 对应 SHA256 为 `efe3ec7ca12c3b192f7b493922af5e66d0fa9da19caacb0b8fa46514351cf515`、`c3a353e96cef6f3411274a548ec076f1d8bf3517d66857f494a84c52bc40845d`。单场数量只用于确认真实权重、原始文本、实际停止、CE 及共同评分入口。

状态为数据捷径已定位并补充有向对照，`deployment=false`。本次未启动训练。模型是否能在各深度学会这种区别，仍须同一候选实际拟合并在开放场景保持。
