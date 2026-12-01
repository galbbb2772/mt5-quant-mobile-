#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "请先安装 Docker 和 Compose"; exit 1; }
docker compose version >/dev/null
if [ ! -f .env ]; then
  read -rp '输入已经指向本 VPS 的域名（不含 https://）: ' domain
  [[ "$domain" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}$ ]] || { echo "域名不合法"; exit 1; }
  umask 077
  token="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
  printf 'QUANT_DOMAIN=%s\nQUANT_TOKEN=%s\n' "$domain" "$token" > .env
fi
docker compose up -d --build
echo "查看状态: docker compose ps"
echo "连接地址及密钥（不要分享给他人）："
cat .env
