#!/usr/bin/env python3
"""NTTドコモ・NTTドコモビジネスのニュースリリースを集めて releases/ に保存する。

LLMは使わない。新しいリリースだけを本文ごと Markdown にして保存する(保存済みはスキップ)。

使い方:
  python scripts/collect.py                    # 毎日の収集(両社のRSS)
  python scripts/collect.py --backfill 2025-04 # ドコモは指定した年月以降の過去分も一覧ページから取る

NTTドコモビジネス(ntt.com)は記事ページへの自動アクセスを受け付けないため、RSSのタイトル・要約・URLだけを保存する。
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "releases"
JST = dt.timezone(dt.timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; ndb-press-monitor; +https://github.com/asagaio/ndb-press-monitor)"
WAIT = 1.0  # 1リクエストごとの待ち(秒)

COMPANIES = {
    "docomo-business": {
        "name": "NTTドコモビジネス",
        "rss": "https://www.ntt.com/index/rss.xml",
        # ntt.com は記事ページ・過去の一覧への自動アクセスを弾く(403)。配信用のRSSだけを使う
        "rss_only": True,
    },
    "docomo": {
        "name": "NTTドコモ",
        "rss": "https://www.docomo.ne.jp/info/rss/news_release.rdf",
    },
}


# ---------------------------------------------------------------- 通信

def fetch(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
                ctype = r.headers.get("Content-Type", "")
            time.sleep(WAIT)
            return data, ctype
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def decode(data: bytes) -> str:
    for enc in ("utf-8", "cp932"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- 本文の取り出し

SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "button", "select"}
BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section",
         "article", "dd", "dt", "ul", "ol", "figure", "figcaption", "blockquote"}


class MainText(HTMLParser):
    """<main> の中の文字だけを、段落ごとに改行して取り出す。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = 0
        self.skip = 0
        self.parts: list[str] = []
        self.saw_main = False

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.in_main += 1
            self.saw_main = True
        if tag in SKIP:
            self.skip += 1
        if tag in BLOCK:
            self.parts.append("\n")
        if tag in ("td", "th"):
            self.parts.append(" | ")

    def handle_endtag(self, tag):
        if tag == "main" and self.in_main:
            self.in_main -= 1
        if tag in SKIP and self.skip:
            self.skip -= 1
        if tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_main and not self.skip:
            self.parts.append(data)


def html_to_text(page: str) -> str:
    p = MainText()
    p.feed(page)
    text = "".join(p.parts)
    lines = [re.sub(r"[ \t　]+", " ", ln).strip() for ln in text.splitlines()]
    out, blank = [], False
    for ln in lines:
        if not ln:
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(ln)
            blank = False
    return "\n".join(out).strip()


def pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader  # Actions では pip install pypdf

    reader = PdfReader(io.BytesIO(data))
    pages = [(pg.extract_text() or "").strip() for pg in reader.pages]
    return "\n\n".join(p for p in pages if p)


def page_title(page: str) -> str:
    m = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    if m:
        return html.unescape(m.group(1)).split(" | ")[0].strip()
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    return html.unescape(m.group(1)).strip() if m else ""


# ---------------------------------------------------------------- 一覧の読み取り

def item(company, url, title, date, category="", summary=""):
    url = urllib.parse.urlsplit(url.strip())._replace(query="", fragment="").geturl()  # RSSの計測用パラメータを落とす
    return {"company": company, "url": url, "title": re.sub(r"\s+", " ", html.unescape(title)).strip(),
            "date": date, "category": category, "summary": summary.strip()}


def parse_date(s: str) -> str:
    s = s.strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return "-".join(m.groups())
    m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", s)
    if m:
        y, mo, d = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    try:  # RFC 822
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(s).astimezone(JST).strftime("%Y-%m-%d")
    except Exception:
        return ""


def read_rss(company: str) -> list[dict]:
    data, _ = fetch(COMPANIES[company]["rss"])
    root = ET.fromstring(data)
    items = []
    for el in root.iter():
        if el.tag.split("}")[-1] != "item":
            continue
        f = {c.tag.split("}")[-1]: (c.text or "") for c in el}
        cats = [c.text or "" for c in el.iter() if c.tag.split("}")[-1] == "category"]
        date = parse_date(f.get("pubDate") or f.get("date") or "")
        items.append(item(company, f.get("link", "").strip(), f.get("title", ""), date, ",".join(cats),
                          html.unescape(re.sub(r"<[^>]+>", "", f.get("description", "")))))
    return items


def months_since(start: str):
    y, m = map(int, start.split("-"))
    today = dt.datetime.now(JST).date()
    while (y, m) <= (today.year, today.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def backfill_docomo(start: str) -> list[dict]:
    y, m = map(int, start.split("-"))
    first_fy = y if m >= 4 else y - 1
    today = dt.datetime.now(JST).date()
    last_fy = today.year if today.month >= 4 else today.year - 1
    items = []
    for fy in range(first_fy, last_fy + 1):
        url = f"https://www.docomo.ne.jp/info/news_release/year.html?year={fy}"
        page = decode(fetch(url)[0])
        for date, href, title in re.findall(
                r'<p class="time">(.*?)</p>\s*<div class="body"><p><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
            d = parse_date(date)
            if d and d[:7] >= start:
                items.append(item("docomo", urllib.parse.urljoin(url, href), re.sub(r"<[^>]+>", "", title), d,
                                  "ニュースリリース"))
    return items


# ---------------------------------------------------------------- 保存

def release_id(url: str) -> str:
    path = urllib.parse.urlparse(url).path
    path = re.sub(r"^/(about-us/press-releases/news/article|info/news_release|binary/pdf/info/news_release)/", "", path)
    path = re.sub(r"\.(html|pdf)$", "", path)
    return re.sub(r"[^\w-]+", "-", path).strip("-")


def target_path(it: dict) -> Path:
    year = it["date"][:4] or "unknown"
    return OUT / it["company"] / year / f"{it['date'] or 'unknown'}_{release_id(it['url'])}.md"


def already_saved() -> set[str]:
    seen = set()
    for f in OUT.rglob("*.md"):
        m = re.search(r"^url: (.+)$", f.read_text(encoding="utf-8")[:2000], re.M)
        if m:
            seen.add(m.group(1).strip())
    return seen


def yaml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def save(it: dict) -> Path:
    if COMPANIES[it["company"]].get("rss_only"):
        # 本文のページは自動アクセスを受け付けないので、RSSの要約だけを残す
        body, kind = it["summary"], "rss-summary"
    else:
        body, kind = fetch_body(it)
    return write(it, body, kind)


def fetch_body(it: dict) -> tuple[str, str]:
    data, ctype = fetch(it["url"])
    is_pdf = it["url"].lower().endswith(".pdf") or "pdf" in ctype
    if is_pdf:
        body, kind = pdf_to_text(data), "pdf"
    else:
        page = decode(data)
        body, kind = html_to_text(page), "html"
        if not it["title"]:
            it["title"] = page_title(page)
    return body, kind


def write(it: dict, body: str, kind: str) -> Path:
    path = target_path(it)
    path.parent.mkdir(parents=True, exist_ok=True)
    fetched = dt.datetime.now(JST).strftime("%Y-%m-%dT%H:%M:%S%z")
    path.write_text(
        "---\n"
        f"company: {it['company']}\n"
        f"company_name: {COMPANIES[it['company']]['name']}\n"
        f"title: {yaml_str(it['title'])}\n"
        f"date: {it['date']}\n"
        f"url: {it['url']}\n"
        f"category: {yaml_str(it['category'])}\n"
        f"format: {kind}\n"
        f"fetched_at: {fetched}\n"
        "---\n\n"
        f"# {it['title']}\n\n{body}\n",
        encoding="utf-8",
    )
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", metavar="YYYY-MM", help="この年月以降の過去分も一覧ページから取る")
    ap.add_argument("--only", choices=list(COMPANIES), help="片方の会社だけ")
    ap.add_argument("--limit", type=int, default=0, help="保存する件数の上限(試験用)")
    args = ap.parse_args()

    companies = [args.only] if args.only else list(COMPANIES)
    items: list[dict] = []
    failed_lists = []
    for c in companies:
        try:
            got = read_rss(c)
            print(f"{c}: RSS {len(got)}件")
            items += got
        except Exception as e:
            print(f"! {c}: RSSを取れなかった: {e}", file=sys.stderr)
            failed_lists.append(c)
        if args.backfill and not COMPANIES[c].get("rss_only"):
            try:
                got = backfill_docomo(args.backfill)
                print(f"{c}: 過去分の一覧 {len(got)}件")
                items += got
            except Exception as e:
                print(f"! {c}: 過去分の一覧を取れなかった: {e}", file=sys.stderr)
                failed_lists.append(c)

    seen = already_saved()
    new, dup = [], set()
    for it in items:
        if not it["url"] or it["url"] in seen or it["url"] in dup:
            continue
        dup.add(it["url"])
        new.append(it)
    new.sort(key=lambda x: x["date"])
    if args.limit:
        new = new[: args.limit]
    print(f"新しいリリース: {len(new)}件")

    failed = 0
    for it in new:
        try:
            p = save(it)
            print(f"  + {p.relative_to(ROOT)}")
        except Exception as e:
            failed += 1
            print(f"  ! 本文を取れなかった {it['url']}: {e}", file=sys.stderr)

    if failed_lists or failed:
        print(f"失敗: 一覧 {failed_lists or 'なし'} / 本文 {failed}件", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
