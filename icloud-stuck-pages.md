# iCloud の詰まりの回復

作成日：2026-09-28
改訂日：2026-12-27

vaultをiCloud Driveで同期するとき、未取得、旧版の残存、競合を区別する。

## Macでの受信検査

Swiftを利用できるMacで`python3 scripts/wiki_receipt.py`を実行する。`wiki/`と`index/`配下のMarkdown、直下の`index.md`を検査する。未取得の本文を開かず、読める版のSHA-256とiCloudの状態をメモリ上で収集する。処理中に一覧・状態・ファイル情報が変わると1回やり直す。vaultは変更しない。

出力は集計のみ。終了値0は手元で最新版・競合なし・送信済み・読み取り可、2は保留あり、1は検査失敗。手元で正常でも別端末との一致は未確認。両端末で`scan`した結果を`compare`に渡すと、片側だけの項目、内容の不一致、読取不能、同一内容でも保留する項目を区別できる。検査結果にはパスが含まれるため公開しない。旧版や競合を自動で再作成の依頼に含めない。

## 症状

### 殻のまま読めないページ

TLS を傍受する網（企業・病院のプロキシ等）につながった端末では、iCloud の本体の転送が確率的に失敗する。失敗したページは中身の無い殻（Mac は `SF_DATALESS`、Windows は属性 `0x400000` など）のまま残り、読みにいくと数十秒から無期限に固まる。再取得の操作を何度しても直らない。

同じ端末でも大半のページは届くので、一部だけが読めないという一見矛盾した状態になる。

### 名前のずれ

iCloud for Windows は、他の端末が vault のファイルを削除して作り直すと、その端末では元の名前を消し、`log(1).md` のような `(数字)` 付きの名前だけを残すことがある。中身はクラウドの1本と同じで、名前だけがずれている。放っておくと Claude は元の名前のページを見つけられず、`(数字)` 付きへ書き続けるか、元の名前で新しく作って本当の競合を生む。

## 機序

殻が直らない理由は3段階ある。

1. 本体の転送がネットワークエラーで失敗する（macOS の File Provider の記録では、下り方向に `com.apple.mmcs;23` と `CKErrorDomain;4` が残る）
2. 失敗は一律ではなく確率的に起きる（実測では87%が成功し13%が失敗した）
3. 失敗した項目は転送が抑制され（`item_throttled`）、自力で復帰しない。再取得を要求しても、抑制された項目は転送されない

抑制は項目に紐づくので、別の端末でページを削除して作り直すと新しい項目になり、抑制が外れる。ただし同じ内容で作り直すと同一の実体として扱われ、抑制も引き継がれる。1バイトでも内容を変えれば別の実体になる。依頼方式はこの2点に沿って作ってある。

傍受している網の管理者に iCloud の除外を頼めば根本から直るが、組織が iCloud の業務利用を認めていない場合は頼めない。その場合は、この失敗を直せない制約として扱う。

## 仕組み

### 依頼方式

受信側（殻が残る端末）が詰まりを見つけて依頼し、発信側がそれに応じて作り直す。発信側からは受信側で何が詰まっているか見えないので、読めているページまで作り直さないよう、依頼を起点にしている。本体は `scripts/llm-wiki-rehydrate.py`。

- 受信側：セッション開始のフック `llm-wiki-stuck-report.sh` が `llm-wiki-rehydrate.py report` を裏で起動する。vault の `.md` のうち殻を1件ずつ読みにいき、すぐエラーで返ったものは8回まで読み直し、それでも読めないもの（1件90秒まで）を vault の `.rehydrate/requests/<端末名>-<時刻>.txt` に書く。報告は3時間に1回までで、自分の依頼が未処理のまま残っていれば出し直さない（24時間で失効）
- 発信側：`llm-wiki-rehydrate.py serve` を30分ごとに呼ぶ。依頼に載ったページを読み、バックアップを取り、まとめて削除して2分空け、内容を変えて1回だけ書き戻す。片付いた依頼は消す
- 内容の変え方：索引（`> 生成 ` の行を持つもの）はその行の末尾に `<!-- rehydrate <時刻> -->` を付ける。`wiki-index.py --check` と `wiki-health.py` はこの行を比較から外しているので、索引の食い違いにならない。それ以外のページは末尾に同じ目印の行を置き、前回の目印は置き換える。どちらも Obsidian では見えない
- 見送るもの：作り直してから30分以内の依頼（まだ配信の途中とみなす）、読んだあとに他の端末が更新したページ、発信側でも読めないページ（次回に回す。7日で依頼ごと捨てる）、`.md` 以外、vault の外を指すパス
- 受信側の記録：`report` は動くたびに、そのときの接続先（手元の IP と、iCloud の本体を配る `cvws.icloud-content.com` の証明書の発行者）と、読めないページとエラーを `report.log` に書き、末尾200行を vault の `.rehydrate/status/<端末名>.log` へ写す。他の端末からはこれを読む。発行者が Apple でなければ、その時点で通信が傍受されている
- 端末の状態：`~/.claude/state/llm-wiki-rehydrate/` に `report.log`・`serve.log`・作り直しの記録 `recreated.json`・作り直す前の版 `backup/<時刻>/`（30日で消す）を置く

作り直しは削除を伴い、削除は全端末へ伝わる。削除から書き戻しまでの2分間は、他の端末からそのページが見えない。

### 発信側の条件

どの端末も vault へ書け、書いた内容は iCloud へ上がる。発信側とはそのことではなく、この方式で作り直しを引き受ける役のことで、vault ごとに1台だけ決める。作り直しは、発信側が自分の手元の版を読み、目印を足して書き戻す操作だからである。

- vault の全ページの実体を読める。傍受のある網にいる端末は、自分も殻を抱えるので向かない
- 手元の版が最新である。発信側の版が他の端末の更新をまだ受け取っていないと、作り直しで古い版に戻してしまう。いちばん書き込む端末は自分の版が最新なので向いている
- 1台だけにする。作り直しの排他は端末の中にしか無いので、2台で回すと同じページを同時に消して作り直し、名前のずれや競合を生む
- 定期的に動いている。常時稼働でなくてもよい。止まっている間も依頼は vault に残り、動いたときに片付く。受信側は未処理の依頼を24時間で出し直し、発信側は処理できない依頼を7日で捨てる。止まっている時間がそのまま、受信側で読めない時間になる

### 名前ずれの修復

`llm-wiki-name-check.sh` はセッション開始時に `~/llm-wiki` を走査し、元の名前が無く `(数字)` 付きが1つだけあるときに元の名前へ戻す。元の名前と並んで残っているときや候補が2つ以上あるときは、どれが正か機械では決められないので動かさず、その一覧を Claude に知らせる。vault が無い端末やずれが無い端末では何も出さない。

改名はその端末での名前を直すだけで、中身は変えない。手で同じ改名をしたときは、差し戻しもゴミ箱への退避も起きなかった。

作り直しでページが `名前(1).md` へずれると wiki のリンクが切れるので、Windows の受信側では依頼方式より先にこちらを登録する。

## 登録

### 前提

以下のコマンドは、このリポジトリの clone を `~/.claude/llm-wiki-template` で指せることを前提にしている。claude-toolkit の `install.py` を使う端末では、`install.py` がこの別名を張る（Windows はジャンクション）。使わない端末では、パスを clone の場所に読み替える。

### 受信側

`~/.claude/settings.json` の `SessionStart` のフック列に次を足す。Windows の受信側は名前ずれの修復も足す。

```json
{
  "type": "command",
  "command": "bash -lc '\"$HOME/.claude/llm-wiki-template/scripts/llm-wiki-name-check.sh\"'",
  "timeout": 30
},
{
  "type": "command",
  "command": "bash -lc '\"$HOME/.claude/llm-wiki-template/scripts/llm-wiki-stuck-report.sh\"'",
  "timeout": 15
}
```

`settings.json` を全端末で共有しているときは、端末ごとに登録を分けられない。共有の設定に1つ登録し、発信側では何もせず終わるようにする（`"command"` の先頭に `[ -f "$HOME/Library/LaunchAgents/llm-wiki.rehydrate-serve.plist" ] && exit 0;` を置く）。

確かめるときは `python3 ~/.claude/llm-wiki-template/scripts/llm-wiki-rehydrate.py report --force --dry-run` を打ち、`~/.claude/state/llm-wiki-rehydrate/report.log` の最後の行（殻・読みにいった・読めないの件数）を見る。`--dry-run` を外すと依頼を書く。

### 発信側

上の「発信側の条件」に合う端末を1台選ぶ。

Mac では次を実行する。launchd に `llm-wiki.rehydrate-serve` として登録し、ログイン中は30分ごとに `serve` を回す。`status` で動いているか、`uninstall` でやめる。

```bash
bash ~/.claude/llm-wiki-template/scripts/llm-wiki-serve-launchd.sh install
bash ~/.claude/llm-wiki-template/scripts/llm-wiki-serve-launchd.sh status
```

`status` の `last exit code = 0` と、`~/.claude/state/llm-wiki-rehydrate/serve.log` の最後の行を見る。依頼が無い回は何も書かない。`serve.log` に `Resource deadlock avoided` が続くときは、登録が古く、未取得の依頼を取り寄せる設定（`MaterializeDatalessFiles`）が入っていない。`install` をやり直す。

Windows では PowerShell で次を実行する。iCloud for Windows はサインインしている間しか同期しないので、ログオン中だけ動く設定にしている。

```powershell
$exe = (& py -c "import sys; print(sys.executable)").Trim()
$w = Join-Path (Split-Path $exe) "pythonw.exe"
$script = "$env:USERPROFILE\.claude\llm-wiki-template\scripts\llm-wiki-rehydrate.py"
$action = New-ScheduledTaskAction -Execute $w -Argument "`"$script`" serve"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "llm-wiki-rehydrate-serve" -Action $action -Trigger $trigger -Settings $settings -Principal $principal
```

`Get-ScheduledTaskInfo -TaskName llm-wiki-rehydrate-serve` の `LastTaskResult` が `0` なら動いている。やめるときは `Unregister-ScheduledTask -TaskName llm-wiki-rehydrate-serve`。

