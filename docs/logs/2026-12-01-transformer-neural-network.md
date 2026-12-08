# 2026-12-01 二维 Transformer 神经网络图

- 日期：2026-12-01（Asia/Shanghai）。
- 问题：用户认为流程框不够直观，希望看到 token、神经元层级与连线，并要求联网检索参考。用户明确选择二维图。
- 根因：原动画是算子卡片，未展开 token 间的注意力连接和向量通道。
- 处理：独立编写 `internal/server/web/neural-network.js`（不复制第三方代码），SVG 展示输入token、embedding点阵、各Block的K/V、经LN₁后的Q、注意力头、拼接投影、残差、FFN四列、最终归一化和词表候选。蓝线宽度以内联样式编码真实注意力权重；紫线Q、橙色残差、灰色结构线区分。添加缩放、token窗口、适应宽度、点击跳转、按阶段流动动画。打开Debug不发起前向；由按钮触发。
- 数据真实性：trace扩展返回每个位置的真实embedding、每Block输出和final_norm。点阵显示前8通道；最多8个独立位置，其他位置均值聚合，其注意力线使用完整概率和。只展开最后Query的内部计算，其他位置输出来自真实前向。FFN明确D输入/4D预激活/4D激活/D输出，激活边逐通道。
- 参考：[Transformer Explainer](https://poloclub.github.io/transformer-explainer/)、[BertViz](https://github.com/jessevig/bertviz)；另研究了 [LLM Visualization](https://bbycroft.net/llm)，用户未选择三维。
- 证据：`node --test internal/server/web/neural-network.test.mjs` 2项覆盖分组不丢位置和聚合概率守恒；`TestDebugMetadataAndTrace` 验证全部序列边界形状、最后位置与详细trace逐项相同。浏览器确认79种实际线宽、Q标签包含LN₁、FFN升维192维、SVG末尾y=1507在1530高度内，375px文档无横向溢出（图在内部可滚动），无浏览器error。完整Go build/vet/test和Node15项在最终集成后通过。
- 原始输出：`out/neural-token-replay-20261201-155959/` 中的model、各步trace与hashes；模型仍是 `out/rabbit-ascii-4k.json`，SHA256 `c791edd44615752e347633f0385e7e7ea6ab642a18adc4639eee064c6458f63a`。无训练、无权重修改。
- 状态：已解决；与后续逐输出token回放一起更新本地8080和8081。代码测试通过不代表模型推理能力通过。
