# 从扩量名字权重修复聊天和工具回归

日期为 2026-12-02。I 的 2,000 步检查点在固定公开生名上从 47/120 对八问全对升至 102/120 对，含长名字的 41 对从 0 对升至 24 对，熟名新搭档从 92/256 对升至 253/256 对。另开的一组混长生名从 3/192 升至 76/192。I 同时触发两个旧能力门，聊天 75/100 对 A 的 81/100，工具 90/100 对 run1 的 98/100。I 于 02:21:24+08:00 在 2,000 步停止。

已定位到的表现包括多轮回复错误、城市参数选择错误。以同题轨迹统计，相对 run1 的工具有 9 段从对变错，其中 4 段首次错误在调用参数，5 段首次错误在文字回复。工具原生训练补充材料中，一部分额度仍被简单单次调用消费；变天、比温、长数字的样本分配见独立的回放诊断。单凭这些观察尚不能确定回归只有一个根因。

R 直接从同一 I2k 权重继续训练。模型 SHA256 为 `bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6`；本地文件 `out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-021752-expanded-name-role-2k.json` 已按压缩和解压两道 SHA 核验，另存终态元数据。启动记录位于 GPU `/root/autodl-tmp/old-tools-repair-R-20261202-v1`，日志为同目录 `training.log` 和外部 `.controller.log`。

训练端于 02:25:10+08:00 登记开始，新 Adam，普通 assistant-token 行平均交叉熵，bfloat16 GPU。batch 120、lr 0.00005、seed 42，最多 1,024 步；每 32 步输出时间及 loss，每 128 步保存研究权重。使用 670,442 行源数据，全源名义 0.183 epoch，分层采样后的真实各源曝光分别记录。65% 旧任务回放中，六项各 8 行，另外 6 行聊天、24 行工具补充；聊天总数 14 行，工具总数 32 行，没有排除旧能力。余下 42 行分别为扩量单事实 22、混长 10、原单事实 4、原两跳 2、伙伴检索 2、字符回声 2。训练材料只来自冻结的训练源。修复采样器按训练数据中已存在的工具轨迹重分配，不取评测题或答案。实际更新的每一个源和行号以二进制轨迹留存。

原 I 所有来源和 R 源 SHA、张量实现及解释器指纹随 `inputs.json` 记录。R 引擎包为 `out/old-tools-repair-R-engine-20261202-v1/r-engine.tar.xz`，SHA256 为 `0b76dcac6fda911eca3d68ac349b68d53392a1bfa049f7d6788000f529689c0c`，内容清单为 `8279234c550f0dedf9a872e341ec3bf622616a1654873e4efb826ec2d95bf237`。不使用 Go fast-kernel，部署标记为 false。

0、128、512、1,024 步检查固定六能力、原及扩量名字、混长名字、旧问法及单事实桥接、两跳改线。在纠正已登记的聊天及工具失分期间允许走到下一个检查点；出现新的超容差回归则停止。只有六项与名字保持全部通过的实际检查点才可进入下一阶段。零步复核实测重现 A/chat 与 run1/tools 两项失败。此处的训练启动及分配证据不能证明能力已经修复，实际得分按各门同一份权重的逐题结果追加。

## R 第 0 步独立逐题复核

权重 SHA256 为 `bde933f914c5e5dd26b85faccff997514586b8177c93e9b4623a83cc1a301bb6`，600 段六项的实际结果依次为 6/62/75/97/90/24。

| 开放姓名与训练姓名 | 复制八问 | 位置八问 | 大小八问 | 全24问 |
| --- | ---: | ---: | ---: | ---: |
| original/train | 381/384 | 379/384 | 377/384 | 371/384 |
| original/dev-known | 98/120 | 98/120 | 97/120 | 84/120 |
| original/dev-novel | 104/120 | 103/120 | 102/120 | 95/120 |
| expansion/train | 126/128 | 126/128 | 125/128 | 121/128 |
| expansion/dev-known | 253/256 | 254/256 | 253/256 | 248/256 |
| mixed-length/dev-known | 101/192 | 114/192 | 86/192 | 62/192 |
| mixed-length/dev-novel | 82/192 | 86/192 | 76/192 | 52/192 |

独立两跳的熟名/生名全部十二问各为 0/120、0/120。门控越界项为 ['matrix/A/chat', 'matrix/run1/tools']，该节点是否合格为 False。
原始包 `out/reasoning-expansion/clean-goal-20261201/old-tools-repair-R-audit-20261202/step-0.tar.xz`，SHA256 `e738e74fcceef99dc682956ea07b96df021cdabd4619b12cdd5cac77b6cd06d9`。

## R 第 128 步独立逐题复核

权重 SHA256 为 `bb50a293d6cf12b6297562a42851d4e8ab9edfbbda2b61f379efee9a74022038`，600 段六项的实际结果依次为 6/60/75/96/92/24。

| 开放姓名与训练姓名 | 复制八问 | 位置八问 | 大小八问 | 全24问 |
| --- | ---: | ---: | ---: | ---: |
| original/train | 383/384 | 384/384 | 383/384 | 382/384 |
| original/dev-known | 108/120 | 106/120 | 103/120 | 98/120 |
| original/dev-novel | 109/120 | 104/120 | 103/120 | 97/120 |
| expansion/train | 127/128 | 127/128 | 125/128 | 124/128 |
| expansion/dev-known | 255/256 | 252/256 | 248/256 | 245/256 |
| mixed-length/dev-known | 158/192 | 145/192 | 137/192 | 107/192 |
| mixed-length/dev-novel | 113/192 | 105/192 | 88/192 | 59/192 |

独立两跳的熟名/生名全部十二问各为 0/120、0/120。门控越界项为 ['matrix/A/chat', 'matrix/run1/tools', 'retention/matched/familiar/left-right', 'retention/matched/familiar/larger-smaller', 'retention/matched/public_novel/left-right', 'retention/matched/public_novel/larger-smaller']，该节点是否合格为 False。
实际回放 9984/15360 行次，轨迹指纹 `b68f0a4f9234177751593e463426686ac41cb70b4412195d40be1cff26008fa2`。各源真实分母、行次与有效 epoch 见独立 JSON。
同题 tools 相对 I2k 新正确 2 段、新失分 0 段。
同题 chat 相对 I2k 新正确 0 段、新失分 0 段。
同题 chat 相对 A 新正确 0 段、新失分 6 段。丢失段首次错误为 text 6。
同题 tools 相对 run1 新正确 1 段、新失分 7 段。丢失段首次错误为 get_weather/city 3、自然语言回复 4。
原始包 `out/reasoning-expansion/clean-goal-20261201/old-tools-repair-R-audit-20261202/step-128.tar.xz`，SHA256 `7c67419e509ac1acedcb343c707dd2487bbd148e026e418cd3d8942239564176`。

## R 终态与实际优化器输入

真实终态 gate-stopped，完成 128 次更新，结束 2026-12-02T02:29:53+08:00，最后优化批损失 0.129749。逐步解码训练器写出的 5 字节源索引与行号，核对 15360 行，每个更新的八来源、六类回放计数及各评分节点累计 SHA 全部吻合。合格节点为 []。终态包为 `out/reasoning-expansion/clean-goal-20261201/old-tools-repair-R-audit-20261202/terminal.tar.xz`，SHA256 `b4ebb22747a4d63a71da9e7648043c4b8fd1fff70492f7637bff2c773c8a5576`。

## 保持门失分与原始输出 SHA256

同题旧姓名熟名的左右位置双对从 54/100 降至 47/100，大小双对从 44/100 降至 33/100。公开生名的对应数值为 40/100 降至 32/100、32/100 降至 22/100。128 步时出现这四项新回归，因此 512、1,024 步都没有发生。

| 原始逐题文件 | R0 | R128 |
| --- | --- | --- |
| bridge-one | `e280e7b8642fa2297f663ca0fe48afaaf730dbe22c200366af0c3da5ec1aa30c` | `4dde088522f607f9107726071f8f31bc270b03b14a21cd2589ac587a79193fe1` |
| expansion/dev-known | `53e0616854b87fdede8eb262fb601878a99521bb78659d4bdb5cdb8f9150fc07` | `b8c5534d16452f177655ce4172f145bcf01b9fa196b49c76288b81fa1ae9ee26` |
| expansion/train | `0c3583565147b79ad334819c8336c7037e2542fc87206cf257dd6d2e0b777332` | `31a7780963fe03519835bc09f4109df3b8f60d5784c64cf9c4104a65ebbcf10a` |
| independent-h2 | `b9690f683af51237abd2e27c51b46c40351cbc6719e07f6740377dc4f8063e2c` | `223b2d2e9cde2b2e16dc8a8a2befc7e619e8b5432eb1c0c06cbca71886322314` |
| matched-name | `41ebde5e86f29592d7097d042a57cc3bc93af11d2b128b76e9310578273297a2` | `5ae9ffadedf99f75b1ecae19807424d8e5242c3f8024ed9abe8fcd6aee59bfe5` |
| matrix | `63095a544b2d120a55701068ed4fc8a903b0bb36aeb766cf049436e1c7f62bf3` | `62338ab20afa9a608cb303967cfa1f58c91fe5ab0cd1bcbff691ee5e2f37898b` |
| mixed-length/dev-known | `c625789bce158c181bcd271a213493497cbe2c8007608234b7d4ed94a3caac61` | `618c42a6f9fb5da409c84d10a31c301a97a6cf4c4562a86aedc4cde372723ab4` |
| mixed-length/dev-novel | `eceda8091088e0f234adfd70bffa3fdcffc5a5f26f8674415146dba6795c8874` | `4e799197a82cbd4c71ce2bbaffb4c11395c46583e2592cc90f9bf9dfe5b13b81` |
| open100 | `478916a3eb2020c4d3f3bb114f9d4711b77a91364e0950ab1afebda595997928` | `70d661cd687c1e137699d418f54bbbac397bf5c1a0a1e6208cd5ff4f0f38fd0b` |
| original/dev-known | `ad863ef47bd2dea06cf87e34b745fc20d4fbdfa401173ef89f6df31c7c565c31` | `91cbc63f232fa57ba6a293fb03acc4c9decd1cb9645dcdd0b1565322488040b2` |
| original/dev-novel | `29eb7dbb7842f4f897f6a9cbf405091b3af2b3d091a24de601f2f3a9c5fe3a0d` | `20fe0982fd72978681d07497d8f9941cbde460c6d1ffaae765e404086816173c` |
| original/train | `2e1b0a5ebb98ec1f6da98427c1368370b9a79c4ed9035b97df36bc97e48740da` | `a91f98a7075252313f45ae15e342098b7a1af83e0cc42343ef1e63fc69ee5db7` |
| tiny16 | `006522045918787b70620167441acc764136df6a7d165089dd12529fee042e4f` | `edd9456cdc10d7bcd24f790eaab265f9bec11327fa12d92bc3b7fb95ecffbb18` |

## 终态权重归档

正式研究归档文件为 `out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-022953-chat-tools-repair-128.json`，以真实终态时间命名。普通模型 SHA256 `bb50a293d6cf12b6297562a42851d4e8ab9edfbbda2b61f379efee9a74022038` 与远端侧车及各面板一致。对应 `.json.meta.json` SHA256 为 `39cf493090e7762a2358f9620252f4762461d1d99f8cd1645e1a23a46615c74d`，原始训练侧车 SHA256 为 `7a93f048254cb3f9d4ed0e25fa853b74de8f302819f9ee63681d53a71d3aeda4`，`.xz` 传输文件 SHA256 为 `90e2bf3092db22187082e3d914a17eadec106f4891045d2c897fed37b5ddd79a`。此终态是否通过全部硬门为 False，部署状态为 false。
