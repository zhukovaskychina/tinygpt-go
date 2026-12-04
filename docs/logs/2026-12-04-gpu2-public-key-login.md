# 2 号临时 GPU 公钥免密登录

- 日期：2026-12-04（Asia/Shanghai）；标准 SSH 验证时间：2026-12-04T09:49:33+08:00。
- 问题：用户提供 2 号临时 GPU，要求免密访问并更新 AGENTS.md。
- 根因：本机尚未验证新端口的主机身份和公钥访问；并非模型或训练问题。
- 处理：使用用户提供的密码完成一次认证，核对服务器公钥；远端已有本机 `tinygpt_gpu_ed25519.pub`，无需重复追加。确认远端 `/root/.ssh` 与 `authorized_keys` 权限为 700/600，登记本机 `known_hosts`。在 AGENTS.md 新增 2 号机连接说明。密码与私钥内容未写入仓库或日志，未创建密码文件。
- 证据：Paramiko 公钥独立重连返回 `public_key_login_ok`；随后下述标准 OpenSSH 命令退出码 0，返回 `gpu2_batch_publickey_ok`、主机名及含时区时间戳。

```powershell
ssh -i ~/.ssh/tinygpt_gpu_ed25519 -p 32837 -o BatchMode=yes -o PreferredAuthentications=publickey -o PasswordAuthentication=no -o StrictHostKeyChecking=yes -o ConnectTimeout=10 root@connect.cqa1.seetacloud.com 'printf "gpu2_batch_publickey_ok\n"; hostname; date -Iseconds'
```

- 地址：`root@connect.cqa1.seetacloud.com:32837`。
- 主机密钥指纹：`SHA256:6zkijTPdPT6WfS5rwH9cKmrjcUOEAXfeneFegE8bUbw`（ssh-ed25519；新端口首次接入记录）。
- 主机名：`autodl-container-d9f4fe5ygc-2f346799`。
- GPU 实测：`NVIDIA RTX 6000D, 85651 MiB`。
- 状态：已解决，公钥批处理登录验证通过。未修改训练/推理代码、检查点或数据，未启动任何训练或蒸馏任务；本次无训练输入/检查点 SHA256。未运行 Go 测试，访问配置验证不代表模型能力通过。
