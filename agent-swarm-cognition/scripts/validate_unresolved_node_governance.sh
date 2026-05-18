#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[1/4] 检查裸 wikilink"
if rg -n '\[\[[^]]+\]\]' "$ROOT" -g '*.md'; then
  echo "发现裸 wikilink，违反未解析节点治理协议。"
  exit 1
fi

echo "[2/4] 检查本地绝对路径 Markdown 链接"
if rg -n -P '\]\((/mnt/|/home/|[A-Za-z]:[/\\])' "$ROOT" -g '*.md'; then
  echo "发现本地绝对路径 Markdown 链接，不允许进入 release。"
  exit 1
fi

echo "[3/4] 检查内部 Markdown 目标存在性与边界"
perl -MCwd=abs_path -MFile::Basename=dirname -e '
  use strict;
  use warnings;

  my $root = abs_path(shift @ARGV);
  my $bad = 0;

  sub within_root {
    my ($path, $root_path) = @_;
    return index($path, "$root_path/") == 0 || $path eq $root_path;
  }

  for my $file (@ARGV) {
    open my $fh, "<:encoding(UTF-8)", $file or die "failed to open $file: $!";
    local $/;
    my $text = <$fh>;
    while ($text =~ /\[[^\]]*\]\(([^)#]+\.md)(?::\d+)?\)/g) {
      my $target = $1;
      my $resolved = $target =~ m{^/}
        ? abs_path($target)
        : abs_path(dirname($file) . "/" . $target);
      if (!defined $resolved) {
        print "$file:$target\n";
        $bad = 1;
        next;
      }
      if (!within_root($resolved, $root)) {
        print "$file:$target\n";
        $bad = 1;
      }
    }
  }

  exit($bad ? 1 : 0);
' "$ROOT" $(find "$ROOT" -name '*.md' -print)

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
