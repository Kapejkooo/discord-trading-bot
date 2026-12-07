#!/usr/bin/env bash
# Runs the bot 24/7 on a Linux server (Ubuntu/Debian), restarts on crash and after reboot.
#   git clone https://github.com/Kapejkooo/discord-trading-bot /opt/discord-trading-bot
#   bash /opt/discord-trading-bot/install_server.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
apt-get update -qq && apt-get install -y -qq python3-venv python3-pip >/dev/null
if [ ! -f .env ] || grep -q "put-your-bot-token-here" .env; then
  cp .env.example .env
  read -rsp "Paste the bot token (nothing is shown while you paste), then Enter: " TOKEN; echo
  sed -i "s|^DISCORD_TOKEN=.*|DISCORD_TOKEN=${TOKEN}|" .env
fi
chmod 600 .env
mkdir -p data
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
cat > /etc/systemd/system/discord-trading-bot.service <<UNIT
[Unit]
Description=Kapejko Discord Trading Bot
After=network-online.target

[Service]
WorkingDirectory=$DIR
EnvironmentFile=$DIR/.env
ExecStart=$DIR/.venv/bin/python -m bot.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now discord-trading-bot
sleep 6
journalctl -u discord-trading-bot -n 5 --no-pager
echo
echo "Done. Look for 'Logged in as ...' above. Update later: cd $DIR && git pull && systemctl restart discord-trading-bot"
