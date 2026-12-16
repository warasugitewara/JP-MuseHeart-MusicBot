# JP-MuseHeart-MusicBot

[![CI](https://github.com/warasugitewara/JP-MuseHeart-MusicBot/actions/workflows/ci.yml/badge.svg)](https://github.com/warasugitewara/JP-MuseHeart-MusicBot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
[![License](https://img.shields.io/badge/license-GPL--2.0--only-green)](LICENSE)

Python（[disnake](https://github.com/DisnakeDev/disnake) + [Lavalink](https://github.com/lavalink-devs/Lavalink)）で作られた、多機能な Discord 音楽ボットです。

> **📌 オリジナルリポジトリ**: [zRitsu/MuseHeart-MusicBot](https://github.com/zRitsu/MuseHeart-MusicBot) の日本語フォークです。
> 設定ファイル・メッセージの日本語化に加え、YouTube 再生の追従、Uptime Kuma 対応、セキュリティ修正などを独自に行っています（詳細は [NOTICE.md](NOTICE.md)）。

---

## ✨ 主な機能

- 🎮 **インタラクティブプレイヤー** — ボタンで操作できるプレイヤー。`/change_skin` で見た目を変更でき、スキンの自作も可能
- ⚡ **スラッシュコマンド** と プレフィックス付きコマンドの両対応
- 📝 **Song Request チャンネル** — `/setup` で専用チャンネル（フォーラム形式も可）を作成
- 🤖 **1 プロセスで複数 Bot** — トークンを並べるだけで複数の Bot を同時に動かせる
- 🎧 **Last.fm 連携** — Scrobble で再生履歴を記録
- 📢 **リッチプレゼンス（RPC）** — Discord のステータスに再生中の曲を表示
- 🔄 **YouTube 再生プラグインの自動追従** — 起動時に youtube-source を指定バージョンへ更新
- 💓 **Uptime Kuma 対応** — Push モニターで死活監視

---

## 🚀 クイックスタート

### 必要なもの

| 要件 | 説明 |
|---|---|
| **Python 3.11 以上** | 3.13 を推奨（Docker イメージと CI で使用）。3.10 は依存ライブラリの最新版が入らないため不可 |
| **Git** | 更新に使用（ポータブル版は不可） |
| **Java 17 以上** | ローカル Lavalink を使う場合のみ。Windows と Linux（x86/x64）では見つからなければ自動でダウンロード |
| **Discord Bot** | [Developer Portal](https://discord.com/developers/applications) で作成し、**Server Members Intent** と **Message Content Intent** を有効化 |

> ⚠️ ローカル Lavalink を同じマシンで動かす場合、最低 512MB の RAM が必要です。

### 1. 取得

```shell
git clone https://github.com/warasugitewara/JP-MuseHeart-MusicBot.git
cd JP-MuseHeart-MusicBot
```

### 2. セットアップと起動

| OS | 手順 |
|---|---|
| **Windows** | `source_start_windows.bat` をダブルクリック（初回は venv の作成と依存の導入も行う） |
| **Linux** | `bash source_setup.sh` で venv を作成 → `bash source_start.sh` で起動 |

`source_setup.sh` は `.example.env` を `.env` にコピーします。Windows では手動でコピーしてください。

### 3. 設定

`.env` に最低限 `TOKEN` を書けば起動できます。よく使う項目は次のとおりです。

| 項目 | 説明 |
|---|---|
| `TOKEN` | Bot のトークン（必須）。空白区切りで複数書くと複数の Bot が起動する |
| `DEFAULT_PREFIX` | プレフィックス（既定: `!!`） |
| `OWNER_IDS` | オーナーのユーザーID（`\|\|` 区切り） |
| `MONGO` | MongoDB の URL（未設定なら `local_database/` に JSON で保存） |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | 独自の Spotify API キー（任意） |
| `LASTFM_KEY` / `LASTFM_SECRET` | Last.fm 連携（任意） |
| `RUN_LOCAL_LAVALINK` / `LAVALINK_NODE_*` | ローカル Lavalink を使うか、外部ノードを使うか |
| `RUN_RPC_SERVER` | 内蔵の RPC サーバー／Web ページ。`PORT`（既定 80）で公開されるので、不要なら `false` |

全項目と読み込みの順番は **[設定リファレンス](docs/configuration.md)** にまとめています。

---

## 🔄 更新

```shell
bash source_update.sh
```

> ⚠️ `git reset --hard` と `git pull -X theirs` を実行するため、手動で加えた変更は失われます。

更新元はこのフォークです。古いバージョンで `origin` が本家を指したままの場合は、一度だけ切り替えてください。

```shell
git remote set-url origin https://github.com/warasugitewara/JP-MuseHeart-MusicBot.git
```

> 📌 本家は 2026年3月2日以降更新が止まっており、最終コミットまでの内容はこのフォークに取り込み済みです（2026年6月6日）。
> 本家が開発を再開した場合は、`upstream` を追加して手動でマージしてください。
>
> ```shell
> git remote add upstream https://github.com/zRitsu/MuseHeart-MusicBot.git
> git fetch upstream
> git log HEAD..upstream/main --oneline   # 取り込むべき差分があるか確認
> git merge upstream/main
> ```

---

## 📚 ドキュメント

| ドキュメント | 内容 |
|---|---|
| [設定リファレンス](docs/configuration.md) | 全設定項目、読み込みの順番、複数 Bot の動かし方と止め方 |
| [運用ガイド](docs/deployment.md) | systemd・Docker での常時稼働、Uptime Kuma 監視 |
| [Lavalink と YouTube 再生](docs/lavalink-and-youtube.md) | youtube-source の自動追従、Lavalink.jar の検証、オーナー用コマンド |
| [YouTube 再生のトラブルシューティング](docs/youtube-playback-troubleshooting.md) | 再生できないときの調査手順と過去の事例 |

---

## ⚠️ 注意事項

- 個人利用、または自分が管理するサーバーでの利用を想定しています。大規模な公開 Bot としての利用は、最適化の面から推奨しません。
- ソースを変更する場合は Python・disnake・Lavalink の知識が必要です。変更後のサポートは行いません（カスタムスキンを除く）。更新時に変更が失われることがあります。
- YouTube が再生できない場合は、まず [トラブルシューティング](docs/youtube-playback-troubleshooting.md) を確認してください。
- このフォーク固有の問題は [Issue](https://github.com/warasugitewara/JP-MuseHeart-MusicBot/issues) へ、オリジナルの不具合は [zRitsu/MuseHeart-MusicBot](https://github.com/zRitsu/MuseHeart-MusicBot/issues) へ報告してください。

---

## 📜 ライセンス

元のリポジトリと同じ [GPL-2.0-only](LICENSE) です。公開配布する場合はライセンスに従ってください。

- 著作権表示・本家からの変更の告知・第三者ソフトウェアのライセンス: [NOTICE.md](NOTICE.md)
- ボットが扱うデータと外部送信先（運用者向けプライバシーポリシーのひな形）: [PRIVACY.md](PRIVACY.md)

---

## 🙏 クレジット

- **[warasugitewara](https://github.com/warasugitewara)** — このフォークの作者（日本語化・Uptime Kuma 対応など）。実装の一部は Claude Code（AI コーディング支援ツール）を用いて作成しました
- **[zRitsu](https://github.com/zRitsu)** — MuseHeart-MusicBot のオリジナル作者

使用しているライブラリ・プロジェクト:
[disnake](https://github.com/DisnakeDev/disnake)（DisnakeDev）、
[discord.py](https://github.com/Rapptz/discord.py)（Rapptz）、
[wavelink](https://github.com/PythonistaGuild/Wavelink)（PythonistaGuild）、
[Lavalink / Lavaplayer](https://github.com/lavalink-devs)（Lavalink-Devs）、
[Lavalink サーバーリスト](https://lavalink-list.darrennathanael.com/)（DarrenOfficial）、
[Uptime Kuma](https://github.com/louislam/uptime-kuma)（louislam）
