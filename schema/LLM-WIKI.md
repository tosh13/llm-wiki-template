# LLM Wiki 連携

個人用知識ベース `~/llm-wiki/`（vault）を維持管理する。運用規約（schema）の正本は `~/.claude/llm-wiki-template/schema/AGENTS.md`（llm-wiki-template の clone への別名）。wiki に書く前に、そのセッションでまだ読んでいなければ schema を読み、その手順に従う。何を書き何を書かないかも schema「wiki に書くもの」にある。

**エージェントは全プロジェクトの作業中、以下を自律的に行う。ユーザーへの確認は不要。**

- 蓄積すべき知識を見つけたら wiki に反映する（schema「Ingestフロー」）
- 蓄積知識で答えられそうな質問には、wiki を引いてから答える（schema「Queryフロー」）
- 人物（本人を含む）の固有情報は `~/.claude/PERSON-PROTOCOL.md` を厳守する
- セッションを終えるときは下の「セッション終了時」を行う

## セッション終了時

そのセッションで得た新事実・接触記録・訂正を、関与・言及した各 entity に漏れなく反映する（人物は R3。書き方は schema「ページの更新」）。続けて次の2本を実行し、点検が報せた異常のうち直せるものを直して終える。終了ルーチン（`~/.claude/SESSION-END.md` 等）があれば、その Step として行う。

```bash
python3 ~/.claude/llm-wiki-template/scripts/wiki-index.py    # 索引を実体に合わせる
python3 ~/.claude/llm-wiki-template/scripts/wiki-health.py   # 異常が無ければ何も出ない
```
