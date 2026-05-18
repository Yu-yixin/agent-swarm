#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[1/4] 检查裸 wikilink"
if rg -n '\[\[[^]]+\]\]' "$ROOT" -g '*.md'; then
  echo "发现裸 wikilink，违反未解析节点治理协议。"
  exit 1
fi

echo "[2/4] 检查 vault 外部 Markdown 链接"
if rg -n -P '\]\(/mnt/c/Users/yuyix/Desktop/agent-swarm/(?!agent-swarm-cognition/)' "$ROOT" -g '*.md'; then
  echo "发现 vault 外部 Markdown 链接，source reference 被 graph 化。"
  exit 1
fi

echo "[3/4] 检查内部 Markdown 目标存在性"
perl -ne '
  while(/\[[^\]]*\]\(([^)#]+\.md)(?::\d+)?\)/g){
    $p=$1;
    next unless $p =~ m{^/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/};
    if(!-e $p){
      print "$ARGV:$.:$p\n";
      $bad=1;
    }
  }
  END { exit($bad ? 1 : 0) }
' $(find "$ROOT" -name '*.md' -print)

echo "[4/4] 检查 basename 唯一性"
dups="$(find "$ROOT" \
  -path "$ROOT/.claude" -prune -o \
  -name '*.md' -printf '%f\n' | sort | uniq -d)"
if [[ -n "$dups" ]]; then
  printf '%s\n' "$dups"
  echo "发现重复 basename，违反图谱显示唯一性。"
  exit 1
fi

echo "未解析节点治理校验通过。"
