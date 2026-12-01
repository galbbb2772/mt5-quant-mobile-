# Android 更新签名
CI 默认继续生成 debug APK，未配置私钥时不能保证不同构建之间覆盖安装。正式稳定签名使用用户自己保管的 Android keystore。不要把 keystore、密码或 base64 内容提交到公共仓库。
GitHub repository Settings > Secrets and variables > Actions 配置四个 Secrets：ANDROID_KEYSTORE_B64（keystore 的 base64）、ANDROID_STORE_PASSWORD、ANDROID_KEY_ALIAS、ANDROID_KEY_PASSWORD。工作流在 runner 临时目录解码，签名后删除临时文件；所有四项齐全才生成稳定签名 APK（仍是测试构建）。私钥需自行加密备份，丢失不能更新原签名安装。首次由 临时 debug 签名迁移到稳定签名 需先导出策略 ZIP，再卸载不匹配的旧签名应用并安装。后续同包名同证书且 versionCode 增加才可以更新。不要使用公开或共享私钥。
