#!/usr/bin/env bash
# Downloads profile cards into assets/. A card is only replaced when the
# service returns a real SVG, so an outage never breaks the README.
set -u
USER="${1:-Gill-Singh-A}"
OUT="assets"
mkdir -p "$OUT"

CARDS="https://github-profile-summary-cards.vercel.app/api/cards"
STREAK="https://streak-stats.demolab.com/?user=$USER&hide_border=false&date_format=M%20j%5B%2C%20Y%5D"
DARK="background=0D1117&border=2E343B&stroke=2E343B&ring=58A6FF&fire=58A6FF&currStreakNum=E6EDF3&sideNums=E6EDF3&currStreakLabel=58A6FF&sideLabels=8B949E&dates=8B949E"
LIGHT="background=FFFFFF&border=E4E2E2&stroke=E4E2E2&ring=0366D6&fire=0366D6&currStreakNum=24292F&sideNums=24292F&currStreakLabel=0366D6&sideLabels=586069&dates=586069"

fetch() { # name url
  local tmp; tmp="$(mktemp)"
  if curl -fsSL --retry 3 --retry-delay 5 -m 60 "$2" -o "$tmp" \
     && head -c 1000 "$tmp" | grep -q '<svg' \
     && ! grep -qiE 'something went wrong|rate limit|not found|failed to' "$tmp"; then
    mv "$tmp" "$OUT/$1.svg"; echo "ok    $1"
  else
    rm -f "$tmp"; echo "keep  $1 (fetch failed, previous version kept)"
  fi
}

for theme in github_dark:dark github:light; do
  t="${theme%%:*}"; s="${theme##*:}"
  fetch "profile-$s" "$CARDS/profile-details?username=$USER&theme=$t"
  fetch "stats-$s"   "$CARDS/stats?username=$USER&theme=$t"
  fetch "langs-$s"   "$CARDS/most-commit-language?username=$USER&theme=$t"
done
fetch "streak-dark"  "$STREAK&$DARK"
fetch "streak-light" "$STREAK&$LIGHT"
