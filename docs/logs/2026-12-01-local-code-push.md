# 本地代码提交与推送核验

- 日期：2026-12-01（Asia/Shanghai）
- 问题：将工作区累积代码提交并推送；当前终端 PATH 不包含 Go，初次 build/vet/test 均提示命令不存在。
- 根因：Go 已安装在 `C:/Users/zx187/go/go1.27.2/bin/go.exe`，但未加入当前终端 PATH。
- 处理：使用安装路径执行验证；提交已有跟踪文件修改、新增 Go/Python/PowerShell/Shell 源码、文档、数据清单与词表，以及 equations/numeric-compare 配套数据。
- 范围：未跟踪的其余生成数据（约 12 GB）、`weights/` 权重、`__pycache__/` 缓存及忽略的 `.secrets/`、`out/` 保留本地，不纳入本次提交。没有启动训练或修改生产检查点。

## 证据

以下命令均以仓库根目录为工作目录，退出码均为 0：

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' build ./...
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' vet ./...
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test ./...
```

- Python：89 个新增/修改 `.py` 文件经 `ast.parse` 语法检查通过；没有据此声明 GPU 训练或 Python 运行时行为已通过。
- 凭据扫描：待提交文本中未发现实际凭据；GPU 复现文档中的密码参数为占位符。
- 输入 SHA256：

  - `internal/model/gpt.go`：`518458726ea498cb3a2dd60919029164baf05a4dbc253900b3fe4768342a34aa`
  - `internal/cli/commands.go`：`bb5a6bed42d9fa866759accfebca152d1b2d191bd0a64321bc5cf1f650396898`
  - `tools/torch_gpt.py`：`21407a384640ebfc7882cbd3adaee1813b1ecf82e0d69c4f8cbe19a05be87e36`
  - `tools/torch_train.py`：`9d97cdcd93ccc85e93c8d410e9d224ad4423752bea1dc468e7b74e4f7ec11158`

## 状态

已解决当前终端 Go 路径问题；代码构建、静态检查和常规测试通过。推理能力本次未评测，不能由代码测试推断达标。提交与远端同步结果以 Git 提交历史为准。
