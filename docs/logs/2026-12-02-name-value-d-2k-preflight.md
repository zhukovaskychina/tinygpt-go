# D 与 B 同步 2,000 步的本地启动核验

日期为 2026-12-02，上海时间。此次准备的是实验启动包，deployment=false。GPU 训练与同题能力验收由执行端另行记录。

## 问题

B 已能明显改善选定头的证据位置选择，冻结训练场景中该头的 V 经 O、最终归一化和词表层直接读出时，1,656 个金标字符的 top 1 为 0。D 检验增加全词表字符身份监督是否改变最终生成。机制证据及既有权重的测量见同日的 `2026-12-02-name-value-identity.md`。

## 训练合同

D 采用 B 的**真实启动日志**中记录的参数和文件顺序，由 run1 开始，使用新 Adam 状态、固定 lr 0.0001、seed 42、bf16、batch 120、2,000 更新、QK 权重 0.5、第 7 层第 0 头、标准 CE 权重 1。唯一新增训练项是权重 0.25 的 V/O 字符身份交叉熵。CPU Go fast-kernel 不适用。

四个新来源按 30/35/15/20 加权，行数依次为 48,000、336,000、54,000、60,000。旧回放使用原来的 24,000 行六能力回放，SHA256 `cf015266fb6131b8534c7c57548dc11a780e985980d7dbcce7ebeac3f61b1297`。每步 72 行新课、48 行回放，六能力各 8 行且没有类别排除。2,000 步名义总 epoch 为 240,000/522,000≈0.460。输入权重 run1 SHA256 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`。B 的终态权重作为合同来源参与只读校验，SHA256 `2b8ce0bde79ba4bf74b7f4b56e5c1dffadf8f469cfabe9201e9d28c91f7ec7ed`。

构建器核对了原 B 的 train.log、终态 sidecar、采样器源码、标准训练器、QK 实现、训练解释器及数据路径。按相同输入和代码重新计算 240,000 次有序行索引，SHA256 为 `d545567c4a80ac96b9e00333d8a6ad983f2aba0e59519e24a6a4e60963d80ba9`。B 的终态计数与该重建相符，其中四个新来源实际 43,254 / 50,432 / 21,542 / 28,772 行，实际 epoch 约 0.901 / 0.150 / 0.399 / 0.480，每项回放 16,000 行、4 epoch。B 原日志只保存了分源计数。D 会直接记录采样器实际返回的行序摘要，与 B 的重建摘要核对。还要求两臂参与监督的来源行数 67,135、目标字符数 185,210 完全相符。

## 启动包与日志

压缩件 `out/name-value-d-2k-launch-20261202-v1/name-value-d-2k.tar.xz` SHA256 为 `6632d316d80e35f22d55e6eeee852b9ea63d8169ff8acad5e7a0b20f103e8cbb`；内部合同 `d-lock.json` SHA256 为 `d9fb80d24e29648f0a02ec59b180cedb347e519ede28b8072f94cef0e549f7b3`。由 `scripts/package_name_value_d.py` 打包，构建时已运行两种零辅助字节级等价检查，输出保存在包内 `local-zero-validation.txt`。压缩件往返和包内各文件 SHA 均通过核对。

上传 tar.xz 与旁边的 .sha256 到 /root/autodl-tmp 后执行：

```bash
cd /root/autodl-tmp
d=name-value-d-2k-20261202-v1
sha256sum -c name-value-d-2k.tar.xz.sha256 &&
  mkdir "$d" && tar -xJf name-value-d-2k.tar.xz -C "$d" &&
  bash "$d/run_name_value_d.sh" start
```

启动器使用独立同级目录、原子创建的 launch.claim 和不覆写日志的打开模式。共享文件按 B 路径只读，禁写共享 Python 缓存。训练过程写 `$d/train.log`，PID 写 `$d/train.pid`，每 250 步打印损失和时间，每 1,000 步存档。结束时检查终态 checkpoint、sidecar、实测抽样来源和顺序、字符监督计数与各损失。输出 `draws.json`、`verified.json`，可用 `bash "$d/run_name_value_d.sh" --verify-result` 再次核对。

## 状态

本地独立测试覆盖观察采样时 RNG 全状态、行索引、分源计数的逐次一致，以及分源计数相同但顺序摘要错误的拒绝路径。B 与 D 的标准训练器和原 QK 源码逐字节相同。新增 V 损失测试、旧 QK 测试和 Go build / vet / test 均通过。工具与合同已验证，D 的真实 GPU 完成时间、学习结果、六能力变化仍由此次训练产生。
