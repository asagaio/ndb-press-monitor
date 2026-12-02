#!/usr/bin/env python3
"""直近7日に追加されたリリースの一覧を、GitHub Issue の本文(Markdown)として標準出力に出す。

追加が0件なら何も出さない。
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 60000  # Issue本文の上限(65,536文字)に収める

out = subprocess.run(
    ["git", "log", "--since=7 days ago", "--diff-filter=A", "--name-only", "--pretty=format:", "--", "releases"],
    cwd=ROOT, capture_output=True, text=True, check=True).stdout
files = sorted({ln for ln in out.splitlines() if ln.endswith(".md") and (ROOT / ln).exists()})
if not files:
    raise SystemExit(0)

rows = {}
for f in files:
    head = (ROOT / f).read_text(encoding="utf-8")[:3000]
    meta = dict(re.findall(r"^(\w+): (.*)$", head.split("---", 2)[1], re.M))
    title = meta.get("title", "").strip('"').replace('\\"', '"')
    rows.setdefault(meta.get("company_name", "?"), []).append((meta.get("date", ""), title, meta.get("url", "")))

lines = [f"直近7日に追加されたリリース: {len(files)}件", "",
         "ウィキへの反映は、ローカルで `git pull` してから Claude に「今週のリリースを確認して」と頼む。", ""]
for company, items in rows.items():
    lines += [f"## {company}({len(items)}件)", ""]
    for date, title, url in sorted(items, reverse=True):
        lines.append(f"- {date} [{title}]({url})")
    lines.append("")
body = "\n".join(lines)
if len(body) > LIMIT:
    body = body[:LIMIT].rsplit("\n", 1)[0] + "\n\n(件数が多いため以下省略。リポジトリの releases/ を見る)\n"
print(body)
