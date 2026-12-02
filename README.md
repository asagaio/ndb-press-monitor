# ndb-press-monitor

NTTドコモ・NTTドコモビジネスのニュースリリースを毎日集めて `releases/` に保存するリポジトリ。LLMは使わない。集めたものは、週1回まとめて確認してから llm-wiki(NDBのセクション)に反映する。

## 何をいつ取るか

| 会社 | 新着を知る | 本文 | 過去分(2025年4月〜) |
|---|---|---|---|
| NTTドコモビジネス | ntt.com のRSS `https://www.ntt.com/index/rss.xml`(直近40件) | @Press(atpress.ne.jp)の同じリリース。タイトルで突き合わせる | @Press の発行元検索。2025年7月より前は旧社名「NTTコミュニケーションズ株式会社」 |
| NTTドコモ | RSS `https://www.docomo.ne.jp/info/rss/news_release.rdf`(直近25件) | ドコモのページ(トピックスはPDFの文字) | 年度別の一覧 `year.html?year=YYYY` |

- ntt.com は記事ページと過去の一覧への自動アクセスを受け付けない(403)。名乗り(User-Agent)を変えて通すことはしない。本文は、同社がリリースを配信している @Press から取る
- @Press に無いリリース(社員ボランティアなど一部)は、ntt.com のRSSの要約だけを残す(`format: rss-summary`)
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
