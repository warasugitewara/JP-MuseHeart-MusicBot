# Lavalink と YouTube 再生

ローカル Lavalink と、YouTube 再生プラグイン（youtube-source）の扱いについてまとめています。
設定項目の一覧は [設定リファレンス](configuration.md) を参照してください。

---

## 🎬 YouTube再生について

YouTubeは配信方式やクライアント判定を頻繁に変更するため、再生用プラグイン
（[youtube-source](https://github.com/lavalink-devs/youtube-source)）が古いと再生できなくなります。

このフォークでは、起動時に `application.yml` を自動的に調整します。

- youtube-source の依存関係を `LAVALINK_YOUTUBE_PLUGIN_VERSION` の値へ書き換え、
  バージョンが変わっていれば `plugins/` 内の旧jarを削除して再取得させる
- youtube-source から廃止されたクライアント名を後継のものへ置き換える
- `refreshToken` が空のまま oauth が有効になっている場合は無効化する
  （YouTubeへ失敗リクエストを送り続け、IPが制限される原因になるため）

再生できなくなった場合は、まず `.env` でプラグインのバージョンを上げて再起動してください。

```env
# リリース版を指定する場合
LAVALINK_YOUTUBE_PLUGIN_VERSION='1.18.2'

# mainブランチの修正が必要な場合はコミットハッシュを指定
LAVALINK_YOUTUBE_PLUGIN_VERSION='f45bbb7aebfcbc1c553769e04af6cd43afa8b7c3'
```

数字のみの値はリリース版、それ以外（コミットハッシュ等）はスナップショットとして扱われます。
`keep` を指定すると自動更新を行わず、`application.yml` の内容をそのまま使用します。

> 🔒 **安定運用・セキュリティ上の推奨**
> プラグインは Lavalink が起動時にMavenリポジトリから取得します（署名やチェックサムの検証は行われません）。
> 常用する環境では `LAVALINK_YOUTUBE_PLUGIN_VERSION` にリリース版か特定のコミットハッシュを明示し、
> 再生できなくなったときにだけ値を更新してください。
> 既定値の更新に自動追従したくない場合は `keep` を指定します。

---

## 🔒 Lavalink.jar の検証（オプション）

ローカルLavalinkを使用する場合、起動時に `LAVALINK_FILE_URL` から `Lavalink.jar` を
ダウンロードして実行します。既定のURLは第三者が配布するビルドで、署名もチェックサムも
付いていません。また同じリリースタグへ再アップロードされるため、内容は予告なく変わります。

内容を固定したい場合は、起動時のログに表示されるSHA-256を `.env` に記入してください。

```
🔒 - Lavalink.jar のSHA-256: 1c98b9ee0f6a36d2fcc2f516acd856049f8b05bcab3af4fb30a529794bdd0a70
```

```env
LAVALINK_FILE_SHA256='1c98b9ee0f6a36d2fcc2f516acd856049f8b05bcab3af4fb30a529794bdd0a70'
```

設定すると、ダウンロード時と既存ファイルの起動時の両方でハッシュを検証し、
一致しない場合はjarを実行せずに中止します。空の場合は検証を行いません。

> 📌 配布物が更新されると当然ハッシュも変わり、起動が中止されます。
> その場合はログに出力される実際の値を確認し、意図した更新であることを確かめてから
> `LAVALINK_FILE_SHA256` を更新してください。

> 📌 現在の既定値はmainブランチのコミットハッシュです。最新リリースの 1.18.2 では、
> YouTubeがSABR応答を返す環境で再生できない問題が未修正のためです。詳細は下記のドキュメントを参照してください。

### 関連コマンド（ボットのオーナー専用）

| コマンド | 説明 |
|---|---|
| `ytpotoken` | poToken を設定（`Sign in to confirm you're not a bot` が出る場合） |
| `ytoauth` | Googleアカウントを連携して `TV` クライアントを有効化 |
| `ull` | Lavalink.jar を更新して再起動（`-yml` で application.yml も再取得） |
| `rll` | ローカルLavalinkを再起動 |

> ⚠️ `ytoauth` はGoogleアカウントがBANされる可能性があります。
> メインのアカウントではなく、使い捨てアカウントを使用してください。

**再生できない場合の調査手順と過去の事例は
[YouTube再生のトラブルシューティング](youtube-playback-troubleshooting.md) にまとめています。**
