# 設定リファレンス

設定は `.env`（`.example.env` をコピーして作成）に書きます。
各項目の詳しい説明は `.example.env` のコメントにあり、既定値の正は `config_loader.py` の `DEFAULT_CONFIG` です。
このページは、それらを用途ごとに整理した一覧です。

---

## 読み込みの順番

設定は次の順に読み込まれ、**後のものが前のものを上書きします**。

1. `config_loader.py` の既定値
2. 環境変数（既定値にあるキーと `TOKEN`、`MONGO`、`TOKEN_BOT_*`、`TEST_GUILDS_*`、`LAVALINK_NODE_*` で始まるキーだけ）
3. `config.json`（あれば）
4. `.env`

`.env` が最も優先されます。値に空白を含む場合はクォートで囲んでください。

> ⚠️ `UPTIME_KUMA_PUSH_URL` だけは **環境変数からしか読まれません**。
> systemd の `EnvironmentFile=` や Docker の `-e` で渡す場合は効きますが、
> `source_start.sh` / `source_start_windows.bat` で起動したときは `.env` に書いても読まれません。

> 📌 `.example.env` と既定値が違う項目があります。`.env` から行を消すと既定値に戻ります。
> 例: `RUN_RPC_SERVER`（既定値 `true` / `.example.env` は `false`）、`LAVALINK_CPU_CORES`（既定値 `2` / `.example.env` は `1`）

---

## Discord 側の準備

[Discord Developer Portal](https://discord.com/developers/applications) の **Bot → Privileged Gateway Intents** で、次を有効にしてください。

| Intent | 理由 |
|---|---|
| **Server Members Intent** | 必須。ボットは設定に関係なく常に要求する |
| **Message Content Intent** | プレフィックス付きコマンドを使う場合に必要（`MESSAGE_CONTENT_INTENT=true` が既定） |
| Presence Intent | `PRESENCES_INTENT=true` にした場合だけ |

---

## 複数の Bot を動かす

1 つのプロセスで、複数の Bot を同時に動かせます。

```env
# 1 つの変数に空白区切りで並べる
TOKEN='トークン1 トークン2 トークン3'

# 別の変数に分けてもよい（変数名は英数字とアンダースコア）
MYBOT='トークン4'
```

- **トークンの形をした値を持つ変数は、名前に関係なくすべて Bot として読み込まれます。** 同じトークンが重複していれば 1 回だけ起動します。
- 1 つの変数に複数並べた場合、Bot の識別名は `TOKEN_1`、`TOKEN_2` … になります。
- スラッシュコマンドを特定のサーバーだけに即時登録したいときは、`TEST_GUILDS_<識別名>` にサーバーIDを `||` 区切りで書きます（例: `TEST_GUILDS_MYBOT`）。
- 特定のギルド専用の Bot は `guild_bots.json`（`{"ギルドID": ["トークン", ...]}`）でも追加できます。

**Bot を個別に止める方法**: その Bot のトークンを `.env` から外して再起動します（止めるコマンドはありません）。
止めた Bot のスラッシュコマンドは Discord 側に残るので、使わないならサーバーからキックしてください。

---

## 設定項目の一覧

### 基本

| キー | 既定値 | 説明 |
|---|---|---|
| `TOKEN` | — | Bot のトークン（必須）。複数可 |
| `DEFAULT_PREFIX` | `!!` | プレフィックス付きコマンドの接頭辞 |
| `OWNER_IDS` | 空 | オーナーにするユーザーID（`\|\|` 区切り）。ボットへの完全なアクセス権を持つ |
| `INTERACTION_COMMAND_ONLY` | `false` | プレフィックス付きコマンドを無効にする |
| `AUTO_SYNC_COMMANDS` | `true` | 起動時にスラッシュコマンドを同期する |
| `ENABLE_COMMANDS_COOLDOWN` | `true` | コマンドのクールダウン |
| `COMMAND_LOG` | `false` | コマンドのログ |
| `ENABLE_LOGGER` | `false` | ログ・デバッグ出力 |
| `KILL_ON_429` | `true` | Discord のレート制限（429）を受けたら終了する。起動スクリプトは 120 秒後に再起動する |
| `SOURCE_REPO` | このフォーク | `update` コマンドと更新スクリプトの取得元 |
| `GIT_DIR` | `./.git` | git のディレクトリ |

### データベース

| キー | 既定値 | 説明 |
|---|---|---|
| `MONGO` | 空 | MongoDB の URL。空のときは `local_database/` に JSON で保存する |
| `MONGO_TIMEOUT` | `30` | MongoDB の応答待ち（秒） |
| `PLAYER_SESSIONS_MONGODB` | `false` | 再生中のセッションを MongoDB に保存する（`MONGO` が必要） |
| `PLAYER_INFO_BACKUP_INTERVAL` | `45` | プレイヤー情報をローカルに保存する間隔（秒、最小 30） |
| `PLAYER_INFO_BACKUP_INTERVAL_MONGO` | `300` | プレイヤー情報を MongoDB に保存する間隔（秒、最小 120） |
| `DBCACHE_SIZE` / `DBCACHE_TTL` | `1000` / `300` | データベースのキャッシュ件数と保持時間（秒） |
| `SENSITIVE_INFO_WARN` | `true` | 機密情報が見える可能性がある環境で警告する |

### 音楽システム

| キー | 既定値 | 説明 |
|---|---|---|
| `SEARCH_PROVIDERS` | `ytmsearch ytsearch` | 検索に使うプロバイダー（書いた順に優先） |
| `PREFER_YOUTUBE_NATIVE_PLAYBACK` | `true` | 他のサービスの曲も YouTube で再生することを優先する |
| `ONLY_USE_NATIVE_SEARCH_PROVIDERS` | `true` | ネイティブ再生に対応した検索プロバイダーだけを使う |
| `IDLE_TIMEOUT` | `180` | 待機モードで次の曲を待つ時間（秒） |
| `WAIT_FOR_MEMBERS_TIMEOUT` | `180` | ボイスチャンネルが空になってから待つ時間（秒） |
| `VOTE_SKIP_AMOUNT` | `3` | voteskip に必要な票数 |
| `QUEUE_MAX_ENTRIES` | `0` | キューの上限（0 で無制限） |
| `YOUTUBE_TRACK_COOLDOWN` | `20` | YouTube の曲で skip を連打できない時間（秒） |
| `ENABLE_DISCORD_URLS_PLAYBACK` | `true` | Discord の URL・添付ファイルの再生 |
| `ENABLE_SONGREQUEST_MENTION` | `true` | Bot へのメンションで曲をリクエストする |
| `GUILD_DEAFEN_WARN` | `true` | Bot がサーバーミュートされていると警告する |
| `VOICE_CHANNEL_LATENCY_RECONNECT` | `200` | ボイスチャンネルに再接続する Ping の閾値（ms） |
| `MAX_USER_FAVS` | `10` | ユーザーごとのお気に入りの上限 |
| `USER_FAV_MAX_NAME_LENGTH` / `USER_FAV_MAX_URL_LENGTH` | `35` / `90` | お気に入りの名前と URL の最大文字数 |
| `MAX_USER_INTEGRATIONS` | `10` | ユーザーごとの連携の上限 |
| `PLAYLIST_CACHE_SIZE` / `PLAYLIST_CACHE_TTL` | `500` / `1800` | プレイリスト情報のキャッシュ件数と保持時間（秒） |
| `FORCE_USE_DEEZER_CLIENT` | `false` | Deezer をクライアント側で処理する |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | 空 | 独自の Spotify API キー（空なら自動取得のキーを使う） |
| `SPOTIFY_PLAYLIST_EXTRA_PAGE_LIMIT` | `0` | プレイリストの 101 曲目以降を取得する追加ページ数 |

### プレイヤーの見た目

| キー | 既定値 | 説明 |
|---|---|---|
| `DEFAULT_SKIN` / `DEFAULT_STATIC_SKIN` / `DEFAULT_IDLING_SKIN` | `default` | 通常モード／song-request モード／待機中のスキン |
| `IGNORE_SKINS` / `IGNORE_STATIC_SKINS` | 空 | 一覧から外すスキン名（空白区切り） |
| `EMBED_COLOR` | なし | プレイヤーの Embed の色（16 進）。なしなら Bot のロール色 |
| `EXTRA_HINTS` / `HINT_RATE` | 空 / `4` | プレイヤーに出す追加のヒント（`\|\|` 区切り）と表示頻度 |

スキンは `utils/music/skins/` のファイルをコピーして編集すると自作できます。

### Lavalink

| キー | 既定値 | 説明 |
|---|---|---|
| `RUN_LOCAL_LAVALINK` | `false` | ローカル Lavalink を必ず起動する。外部ノードが 1 つもなければ `false` でも起動する |
| `CONNECT_LOCAL_LAVALINK` | `true` | ローカル Lavalink に接続する |
| `LAVALINK_NODE_*` | — | 外部ノードを JSON で指定する（`lavalink.ini` でも可。書式は `lavalink.ini.example`） |
| `AUTO_DOWNLOAD_LAVALINK_SERVERLIST` | `false` | 公開ノードの一覧を `LAVALINK_SERVER_LIST` から取得する |
| `LAVALINK_RECONNECT_RETRIES` | `30` | ノードへの再接続の試行回数 |
| `LAVALINK_INITIAL_RAM` / `LAVALINK_RAM_LIMIT` | `30` / `120` | ローカル Lavalink の初期メモリと上限（MB） |
| `LAVALINK_CPU_CORES` | `2` | ローカル Lavalink が使う CPU コア数 |
| `LAVALINK_FILE_URL` / `LAVALINK_FILE_SHA256` | — / 空 | Lavalink.jar の取得元と SHA-256 |
| `LAVALINK_YOUTUBE_PLUGIN_VERSION` | コミットハッシュ | youtube-source のバージョン |
| `USE_JABBA` | `false` | Windows 以外で Java の導入に jabba を使う |

ローカル Lavalink には **Java 17 以上** が必要です。見つからない場合、Windows と Linux（x86/x64）では自動でダウンロードします。
YouTube 再生と Lavalink.jar の扱いは [Lavalink と YouTube 再生](lavalink-and-youtube.md) を参照してください。

### RPC（リッチプレゼンス）

| キー | 既定値 | 説明 |
|---|---|---|
| `RUN_RPC_SERVER` | `true` | 内蔵の RPC サーバー／Web ページを起動する。`PORT` で全インターフェースに公開されるので、不要なら `false` |
| `PORT` | なし（80） | RPC サーバーのポート |
| `ENABLE_RPC_COMMAND` | `false` | RPC アプリ用のトークン生成コマンド |
| `ENABLE_RPC_AUTH` | `false` | RPC への接続にトークン認証を要求する |
| `RPC_SERVER` | `ws://localhost:$PORT/ws` | Bot が接続する RPC サーバー |
| `RPC_PUBLIC_URL` | 空 | `/rich_presence` に表示する URL |
| `RPC_BOT_SECRET` | 空 | 別ホストの Bot を同じ RPC サーバーに繋ぐときの共有シークレット |
| `RPC_ALLOWED_ORIGINS` | 空 | 接続を許可するブラウザの Origin（空白区切り） |

### Last.fm

| キー | 既定値 | 説明 |
|---|---|---|
| `LASTFM_KEY` / `LASTFM_SECRET` | 空 | [Last.fm API](https://www.last.fm/api) のキー。両方あると連携が有効になる |
| `USE_YTM_TRACKINFO_SCROBBLE` | `false` | Scrobble に YouTube Music の曲情報を使う |

### プレゼンス（ステータス表示）

`LISTENING_PRESENCES`、`WATCHING_PRESENCES`、`PLAYING_PRESENCES`、`CUSTOM_STATUS_PRESENCES`、`STREAMING_PRESENCES` にテキストを書くと、`PRESENCE_INTERVAL`（既定 900 秒）ごとに切り替えて表示します。
複数書く場合は `||` 区切りです。使えるプレースホルダー（`{users}`、`{guilds}`、`{playing}`、`{uptime}` など）は `.example.env` を参照してください。

### ログ・通知・招待

| キー | 既定値 | 説明 |
|---|---|---|
| `UPTIME_KUMA_PUSH_URL` | 空 | Uptime Kuma の Push URL（環境変数でのみ有効。[運用ガイド](deployment.md#uptime-kuma-監視)） |
| `BOT_ADD_REMOVE_LOG` / `BOT_ADD_REMOVE_LOG_CHANNEL_ID` | 空 / `0` | サーバーへの追加・削除を通知する Webhook／チャンネル |
| `ERROR_REPORT_WEBHOOK` | 空 | エラーレポートの送信先 Webhook |
| `AUTO_ERROR_REPORT_WEBHOOK` | 空 | エラーレポートを自動送信する Webhook（機密情報を含みうるので受信側は非公開に） |
| `SUPPORT_SERVER` | 空 | サポートサーバーの招待リンク |
| `ADDITIONAL_BOT_IDS` | 空 | `/invite` に招待リンクを並べる追加 Bot の ID（空白区切り） |
| `INVITE_PERMISSIONS` | `332892794064` | 招待リンクに含める権限 |
| `SILENT_PUBLICBOT_WARNING` | `false` | Bot が「公開 Bot」設定のときの警告を出さない |

### Intents

`*_INTENT` で Gateway Intents を切り替えます。既定値は `.example.env` のとおりで、通常は変更不要です。
Server Members と Guilds はコード側で常に有効になります。
