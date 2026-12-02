# ndb-press-monitor

NTTドコモ・NTTドコモビジネスのニュースリリースを毎日集めて `releases/` に保存するリポジトリ。LLMは使わない。集めたものは、週1回まとめて確認してから llm-wiki(NDBのセクション)に反映する。

## 何をいつ取るか

| 会社 | 取得元 | 保存する中身 | 過去分 |
|---|---|---|---|
| NTTドコモビジネス | RSS `https://www.ntt.com/index/rss.xml`(直近40件) | タイトル・日付・URL・RSSの要約(冒頭の段落) | 取らない |
| NTTドコモ | RSS `https://www.docomo.ne.jp/info/rss/news_release.rdf`(直近25件)と年度別の一覧 `year.html?year=YYYY` | タイトル・日付・URL・本文(HTMLはページの本文、トピックスはPDFの文字) | 2025年4月以降 |

- NTTドコモビジネス(ntt.com)は記事ページと過去の一覧への自動アクセスを受け付けない(403)。配信用のRSSだけを使い、本文は取らない
- ドコモは個人向けのリリースも全部ためる。法人系かどうかはウィキへ反映するときに判定する
- 保存先: `releases/<docomo-business|docomo>/<年>/<日付>_<ID>.md`。保存済み(同じURL)は取り直さない

## 自動実行(GitHub Actions)

- `daily.yml`: 毎朝 07:00 JST に `python scripts/collect.py --backfill 2025-04` を実行し、新しいリリースをコミットする。`scripts/collect.py` を変えて push したときにも1回動く
- `weekly-issue.yml`: 毎週月曜 08:00 JST に、直近7日に追加されたリリースの一覧を Issue にする

## ウィキへの反映

1. `git -C ~/repos/ndb-press-monitor pull`
2. Claude に「今週のリリースを確認して」と頼む。法人系を選び、反映先の案を出す
3. 同意したものだけ llm-wiki に書く

## 手元で動かす

```bash
pip install pypdf
python scripts/collect.py --only docomo --limit 3
```
