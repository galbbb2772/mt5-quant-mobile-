# V1.1 快速部署（继续使用 V1.0 RC1 手机 APK）
1. 在 Windows VPS 下载并解压 V1.1 安装包，右键 INSTALL.cmd，以同一 MT5 Windows 用户的管理员身份运行。安装器将代码放在 %LOCALAPPDATA%\\QuantMobile\\server，不删除已有策略或 token。旧版手动运行的服务须先暂停并停止。Python 3.12.10 仅作为兼容的 Windows 安装器 fallback，若已有 64 位 Python 3.12 则复用；不声称是最新安全版本。
2. 自动下载签名校验通过的官方 Python、安装 MetaTrader5 pip 库，查找 MT5。如果没有 MT5，可尝试官方下载在线安装器（需要本人操作登录；403 仍可能发生，不能保证安装成功）。有预装 MT5 更佳。可先跳过 MT5 完成合成行情验收；登录后 STOP.cmd 再 INSTALL.cmd 配置真实行情。明确确认品种后缀。安装器不索要券商密码、不发送订单。
3. 安装器创建同一用户的 Engine / Bridge 两个计划任务，启动后检查本地 healthz。RDP 断开不等于注销；任务在该用户登录时启动，重启后仍需登录 Windows，不设置自动登录，不承诺注销后 MT5 保持运行。全局风控每次引擎启动均锁定。STOP.cmd 停止任务，不平券商仓位。升级前暂停纸面持仓，备份 data，停止旧任务。任务失败查看 data/engine.log 或 bridge.log。
4. 自动安装 Tailscale，要求本人登录私有网络，按提示启用 MagicDNS/HTTPS。使用 Serve 私有 HTTPS 8443，不使用 Funnel、不开放8765、不买域名。若网络步骤失败，保留已运行的本地服务，单独双击安装目录 NETWORK.cmd 重试。已有不明 Serve/Funnel 配置不会被覆盖。只在自己的私有 tailnet 内使用；禁止把密钥发给任何人。首次安装需可访问 python.org、PyPI、Tailscale，下载403仍可能需要服务商处理。
5. 手机安装 Tailscale，登录相同账号并连接（Android 其他 VPN 可能需暂时关闭）。在已有 V1.0 RC1 APP 设置输入安装器最后显示的 HTTPS 地址和 token。先合成行情测试，再 MT5 纸面模式。实际券商 DEMO 仅原有本地授权单轮验收，REAL 账户不发送订单，外部 EA 不受全局停止控制。
6. 测试范围：Python 单元测试和 Windows PowerShell 解析检查；没有用户 VPS 实际安装、Tailscale 登录、MT5 403 下载成功或实盘验证。默认保留原 API 版本 1.0-rc1，不需要重装 APK。

旧版手动部署目录的 data 不会自动迁入新目录；如已有重要数据，先停止旧服务，在备份后由管理员迁移。首次使用的全新 VPS 无需迁移。安装包不要在公网共享 token；如手机已有其他 VPN，Android 同时运行的 VPN 数量有限，需实际测试。官方安装器或依赖下载失败时可联系服务商，不建议绕过网络限制或关闭安全工具。
