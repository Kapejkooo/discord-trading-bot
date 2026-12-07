#!/usr/bin/env bash
# Kapejko Bot on a Linux server (Ubuntu/Debian): runs 24/7, restarts on crash and after reboot,
# dashboard with HTTPS through Caddy. Safe to run again (update = git pull + run this again).
#   git clone https://github.com/Kapejkooo/discord-trading-bot /opt/discord-trading-bot
#   bash /opt/discord-trading-bot/install_server.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
echo ">> installing packages (1-2 minutes, quiet)"
apt-get update -qq && apt-get install -y -qq python3-venv python3-pip curl >/dev/null

# ---------------------------------------------------------------- .env (secrets stay on this server)
[ -f .env ] || cp .env.example .env
while IFS= read -r line; do                       # add keys that are new in .env.example
  key="${line%%=*}"; [[ "$line" =~ ^[A-Z_]+= ]] && ! grep -q "^${key}=" .env && echo "$line" >> .env
done < .env.example
setval() { sed -i "s|^$1=.*|$1=$2|" .env; }
getval() { grep "^$1=" .env | head -1 | cut -d= -f2-; }
if [ -z "$(getval DISCORD_TOKEN)" ] || [ "$(getval DISCORD_TOKEN)" = "put-your-bot-token-here" ]; then
  read -rsp "Bot token (Developer Portal -> Bot; nothing is shown while pasting), then Enter: " v; echo; setval DISCORD_TOKEN "$v"
fi
if [ -z "$(getval DISCORD_CLIENT_ID)" ]; then
  read -rp "Application ID (Developer Portal -> General Information): " v; setval DISCORD_CLIENT_ID "$v"
fi
if [ -z "$(getval DISCORD_CLIENT_SECRET)" ]; then
  read -rsp "Client Secret for the dashboard (Developer Portal -> OAuth2; Enter = no dashboard): " v; echo; setval DISCORD_CLIENT_SECRET "$v"
fi
mkdir -p data
id kapejkobot >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin kapejkobot
chown -R kapejkobot:kapejkobot data .env      # the bot runs as this user, not as root
chmod 600 .env
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

# ---------------------------------------------------------------- the bot as a service
cat > /etc/systemd/system/discord-trading-bot.service <<UNIT
[Unit]
Description=Kapejko Discord Bot (+ dashboard on 127.0.0.1:8080)
After=network-online.target

[Service]
User=kapejkobot
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python -m bot.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable discord-trading-bot >/dev/null 2>&1
systemctl restart discord-trading-bot

# ---------------------------------------------------------------- HTTPS for the dashboard (Caddy)
URL="$(getval DASHBOARD_URL)"; HOST="${URL#https://}"; HOST="${HOST%%/*}"
if [ -n "$(getval DISCORD_CLIENT_SECRET)" ] && [[ "$URL" == https://* ]]; then
  if ! command -v caddy >/dev/null; then
    echo ">> installing Caddy (automatic HTTPS)"
    apt-get install -y -qq caddy >/dev/null 2>&1 || {
      apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https gpg >/dev/null
      curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
      curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
      apt-get update -qq && apt-get install -y -qq caddy >/dev/null; }
  fi
  if ! grep -q "^$HOST" /etc/caddy/Caddyfile 2>/dev/null; then
    if grep -q "^:80" /etc/caddy/Caddyfile 2>/dev/null; then : > /etc/caddy/Caddyfile; fi   # drop Caddy's demo page
    printf '\n%s {\n    reverse_proxy 127.0.0.1:%s\n}\n' "$HOST" "$(getval DASHBOARD_PORT)" >> /etc/caddy/Caddyfile
  fi
  if command -v ufw >/dev/null && ufw status | grep -q active; then ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; fi
  systemctl enable caddy >/dev/null 2>&1; systemctl reload caddy 2>/dev/null || systemctl restart caddy
fi

sleep 8
echo; journalctl -u discord-trading-bot -n 6 --no-pager -o cat
echo
echo "Done. Look for 'Logged in as ...' above."
[ -n "$(getval DISCORD_CLIENT_SECRET)" ] && echo "Dashboard: $URL  (needs the DNS record '$HOST -> this server' and ports 80+443 open)"
echo "Update later:  cd $DIR && git pull && bash install_server.sh"
