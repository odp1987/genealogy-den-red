#!/usr/bin/env bash
# Деплой genealogy.den-red.ru из GitHub в /var/www/genealogy на сервере Дана.
#
# Что делает:
#   1. git pull --ff-only (деплоится только то, что есть в origin/main)
#   2. rsync site/ -> сервер БЕЗ --delete: файлы, которых нет в репозитория
#      (бэкапы, layouts/ для API ged-layout.service), не трогаются
#   3. проверка: md5 index.html на сервере == md5 в репозитории, и живая страница отдаёт его же
#
# Что НЕ трогает: nginx, ged-layout.service (порт 8790), /var/www/genealogy/layouts.
#
# SSH: на сервере Дана ufw-правило «22/tcp (OpenSSH) LIMIT IN» — не более 6 новых
# подключений за 30 с с одного адреса, иначе «Connection refused» до конца окна.
# Поэтому ВСЕ обращения к серверу идут через один master-сеанс (ssh -M/-S).
set -euo pipefail

REPO=/root/repos/genealogy-den-red
HOST=root@10.77.77.1
DEST=/var/www/genealogy
URL=https://genealogy.den-red.ru

cd "$REPO"
git fetch -q origin
git checkout -q main
git merge -q --ff-only origin/main
SHA=$(git rev-parse --short HEAD)

if [ -n "${DEPLOY_SKIP_UNCHANGED:-}" ] && [ "$SHA" = "$(cat "$REPO/.last-deployed" 2>/dev/null)" ]; then
  echo "no changes: $SHA уже задеплоен"
  exit 0
fi
echo "deploy: $SHA"

CM=/run/genealogy-deploy.sock
SSH="ssh -o ControlMaster=auto -o ControlPath=$CM -o ControlPersist=60"
cleanup() { ssh -o ControlPath=$CM -O exit "$HOST" >/dev/null 2>&1 || true; }
trap cleanup EXIT

# --delete отключён сознательно: на сервере есть файлы вне репозитория.
rsync -rlpt --chmod=Du=rwx,Do=rx,Fu=rw,Fo=r --omit-dir-times \
  -e "$SSH" --exclude '.git*' "$REPO/site/" "$HOST:$DEST/"

LOCAL=$(md5sum "$REPO/site/index.html" | cut -d' ' -f1)
REMOTE=$($SSH "$HOST" "md5sum $DEST/index.html" | cut -d' ' -f1)
LIVE=$(curl -fsSL -m 20 "$URL/" | md5sum | cut -d' ' -f1)

if [ "$LOCAL" = "$REMOTE" ] && [ "$LOCAL" = "$LIVE" ]; then
  echo "$SHA" > "$REPO/.last-deployed"
  echo "ok: index.html на сервере и на сайте совпадает с $SHA"
else
  echo "FAIL: repo=$LOCAL server=$REMOTE live=$LIVE" >&2
  exit 1
fi
