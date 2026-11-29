# LLM Wiki 連携

個人用知識ベース `~/llm-wiki/`（vault）を維持管理する。運用規約（schema）の正本は `~/.claude/llm-wiki-template/schema/AGENTS.md`（llm-wiki-template の clone への別名）。

**Claude Code は全プロジェクトの作業中、以下を自律的に行う。ユーザーへの確認は不要。** wiki に書く前に、そのセッションでまだ読んでいなければ schema `AGENTS.md` を読み、その手順に従う。

- 蓄積すべき知識を見つけたら wiki に反映する（schema「Ingestフロー」）
- 蓄積知識で答えられそうな質問には、wiki を引いてから答える（schema「Queryフロー」）
- セッションを終えるときは下の「セッション終了時」を行う

## 対象と対象外

- 対象：プロジェクト横断で有用な概念・知識・事実／意思決定とその理由／人物の情報（関係性・接触記録・評価）／法令・規制・基準／比較分析・調査結果
- 対象外：プロジェクト固有の設計文書・手順書（そのプロジェクトの `docs/` へ）／プロジェクト固有の一時的な実装詳細／単純なバグ修正・手順実行の記録／git ログやコミット履歴から復元できる情報

## 人物情報の取り扱い

人物（本人を含む）の固有情報は `~/.claude/PERSON-PROTOCOL.md` を厳守する（SessionStart で提示される。提示が無ければ読む）。要点は、属性を述べる前に正規ローカル記録（entity `wiki/entities/<slug>.md`、組織メンバーの基礎情報は各プロジェクトの一次データ）を必ず読む、人名の漢字・役職を推測しない、機微情報も別ストアに分けず entity に `sensitivity` ラベル付きで集約する、の3つ。

## セッション終了時

そのセッションで得た新事実・接触記録・訂正を、関与・言及した各 entity に漏れなく反映する（人物は R3。書き方は schema「ページの更新」）。続けて次の2本を実行し、点検が報せた異常のうち直せるものを直して終える。終了ルーチン（`~/.claude/SESSION-END.md` 等）があれば、その Step として行う。

```bash
python3 ~/.claude/llm-wiki-template/scripts/wiki-index.py    # 索引を実体に合わせる
python3 ~/.claude/llm-wiki-template/scripts/wiki-health.py   # 異常が無ければ何も出ない
```
