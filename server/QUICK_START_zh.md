# V1.2 快速部署（手机原 V1.0 RC1 APK 继续使用）
1. 在 Windows VPS 下载并解压本安装包，双击 INSTALL.cmd，接受管理员权限提示（必须仍是登录 MT5 的同一个 Windows 用户）。首次自动安装 64 位 Python 3.13.17；兼容现有 3.12/3.13 虚拟环境。已安装 MT5 Python 库时直接复用；否则安装固定版本 5.0.6231。第三方下载仅使用官方来源，EXE/MSI 校验签名；下载403仍需服务商处理。未预装 MT5 时可尝试官方在线安装器，但不能保证 CDN 可访问。
2. 登录 MT5（优先独立 DEMO），安装器自动读取服务器与建议品种；确认实际后缀。也可 TEST_ONLY.cmd 完成不依赖 MT5、Tailscale 的本地合成验收（首次仍需要 Python 下载）。不自动发送券商订单。
3. 自动配置 Windows 用户登录时启动的计划任务。保持该用户登录，断开 RDP 不要注销。重启后要重新登录；引擎默认锁定。首次安装目录为 %LOCALAPPDATA%\\QuantMobile\\server，已有该目录 data 保留；其他旧目录的 data 不自动迁移。更新前先暂停并备份 data。
4. 私有 HTTPS 使用 Tailscale Serve 8443；本人登录相同私有 tailnet、启用 MagicDNS/HTTPS。不需要公网域名和 Caddy。不启用 Funnel，不向公网开放 8765。安装器使用 TS_WINUI=0 避免 Windows App SDK 额外依赖。现有 Serve 配置有冲突时停止，不覆盖。NETWORK.cmd 可单独重试网络，不重复安装服务器。
5. 手机安装 Tailscale、登录同一私有网络，在原 APP 填 HTTPS 地址及 token。Android 可能不能同时开启其他 VPN。连接后先做纸面测试；不将密钥上传或截图分享。安装器验证本地和远端 API 鉴权，不代表 MT5 行情或券商成交验收。
6. 安装目录 STATUS.cmd 一键检查任务、内存、CPU、API、行情时效（不输出密钥、余额或策略名）；STOP.cmd 先尝试锁定全局纸面会话再停用任务；START.cmd 重新启用和启动。启动默认锁定，停止不关闭券商真实仓位或外部 EA。NETWORK.cmd 只处理网络。失败日志在 data 下，当前和上一轮启动日志保留，分享日志前检查隐私。
7. 真实行情仍为采样，未改成逐 Tick 原生 EA。DEMO 仍限本地明确授权单轮验收；实盘不开放。Windows 测试包括 PowerShell 语法、Python 单测、真实本地 HTTP 进程启动/重启/鉴权测试，并不等于真实 VPS 安装或 Tailscale/MT5 联调。不要为安装测试再次购买服务器。
