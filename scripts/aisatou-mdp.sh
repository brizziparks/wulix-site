#!/bin/sh
# Change le mot de passe du HUD AISATOU. A lancer sur le NAS.
set -eu
ENVF=${ENVF:-/volume1/docker/arr-stack/aisatou/.env}

trap 'stty echo 2>/dev/null || true' EXIT
stty -echo 2>/dev/null || true
printf 'Nouveau mot de passe (10 caracteres minimum) : '; read -r P1; echo
printf 'Encore une fois : '; read -r P2; echo

[ "$P1" = "$P2" ] || { echo "Les deux saisies different, rien n'a change."; exit 1; }
[ "${#P1}" -ge 10 ] || { echo "Trop court, rien n'a change."; exit 1; }
case $P1 in *"'"*) echo "Pas d'apostrophe, rien n'a change."; exit 1;; esac

umask 077
{ grep -v '^HUD_PASSWORD=' "$ENVF" || true; printf "HUD_PASSWORD='%s'\n" "$P1"; } > "$ENVF.new"
mv "$ENVF.new" "$ENVF"

if [ -z "${NO_RESTART:-}" ]; then
  cd /volume1/docker/arr-stack
  docker compose --env-file /dev/null -f docker-compose.yaml up -d --no-deps --force-recreate aisatou
fi
echo "Mot de passe change."
