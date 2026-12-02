# NOTICE（著作権・変更・第三者ソフトウェアの告知）

## 著作権とライセンス

```
JP-MuseHeart-MusicBot
Copyright (C) zRitsu and MuseHeart-MusicBot contributors (original work)
Copyright (C) 2026 warasugitewara and contributors (modifications)

This program is free software; you can redistribute it and/or modify it
under the terms of the GNU General Public License version 2 as published
by the Free Software Foundation (GPL-2.0-only).

This program is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY
or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License
for more details.
```

- ライセンス本文は [`LICENSE`](LICENSE)（GPL-2.0 の原文）です。GPL の本文は
  「改変不可」と定められているため、著作権表示はこのファイルに記載しています。
- 本家 [zRitsu/MuseHeart-MusicBot](https://github.com/zRitsu/MuseHeart-MusicBot) は
  GPL-2.0 で、"or any later version" の宣言がないため、本フォークも **GPL-2.0-only** です。
  GPL-3.0 / AGPL-3.0 のコードやライブラリとは結合できません（2026-10-01 に AGPL-3.0 の
  依存を除去済み。詳細は [`docs/legal-and-refactoring-review.md`](docs/legal-and-refactoring-review.md) の L-1）。

## 変更の告知（GPL-2 §2(a)）

本リポジトリは本家 MuseHeart-MusicBot を改変したものです。主な変更と時期は以下のとおりです。
ファイル単位の変更内容と日付は、Git の履歴（`git log --follow <ファイル>`）が正となる記録です。

| 時期 | 主な変更 |
|---|---|
| 2026-01 | 日本語化（ボットの表示文言）と disnake 互換性の修正 |
| 2026-06 | 設定ファイル・README の日本語化、Uptime Kuma のハートビート追加（`utils/uptime_kuma.py`）、翻訳漏れ・コマンドオプション名の修正 |
| 2026-08〜09 | ローカル Lavalink の改修（`utils/music/local_lavalink.py`: youtube-source プラグインの自動更新、ダウンロードの SHA-256 検証・不完全ダウンロード検出、YouTube 認証情報の引き継ぎ）、検索プロバイダーの既定変更、更新元をフォークに変更 |
| 2026-10 | AGPL-3.0 / GPL-3.0 依存の除去、Docker イメージへの認証情報焼き込みの防止、確定バグの修正 |
| 2026-12 | 依存関係の破損修正、DB アクセスの削減、Spotify のハング修正、エラーレポートの秘密情報マスク、RPC サーバーの認証強化、外部 API のセッション再利用、残存ポルトガル語の日本語化、対応 Python を 3.11 以上に変更、CI とテストの追加 |

## 同梱している第三者ソフトウェア

| 対象 | ライセンス | 備考 |
|---|---|---|
| `wavelink/` | MIT（Copyright (c) 2019-2021 PythonistaGuild） | Wavelink 0.9.15 を Lavalink v4 対応のため改変したもの。詳細は [`wavelink/README.md`](wavelink/README.md) |
| `wavelink/backoff.py` | MIT（Copyright (c) 2015-2019 Rapptz） | discord.py 由来 |

## 利用者がインストールする依存ライブラリ

本リポジトリは依存ライブラリを同梱しておらず、`requirements.txt` に従って利用者の環境に
インストールされます。2026-12-02 時点の各最新版のライセンス（パッケージのメタデータで確認）:

| ライセンス | パッケージ |
|---|---|
| MIT | disnake, disnake-jishaku, tinymongo, tinydb, tinydb-serialization, humanize, urllib3, cachetools, rapidfuzz, ruamel.yaml, curl_cffi, user_agent |
| BSD 系 / ISC | python-dotenv, psutil, dnspython |
| Apache-2.0 | requests, motor, pymongo, aiofiles, tornado, async-timeout |
| Apache-2.0 と MIT | aiohttp（Apache-2.0 AND MIT）, uvloop（MIT / Apache-2.0）, packaging（Apache-2.0 OR BSD-2-Clause） |
| Unlicense | yt-dlp |

> ⚠️ **Apache-2.0 と GPL-2.0-only について**: FSF は Apache License 2.0 を GPLv2 と
> 非互換としています（GPLv3 とは互換）。本リポジトリはソースコードのみを配布し、
> 依存ライブラリは利用者が別途取得するため、この点は通常問題になりません。
> ただし、**依存ライブラリを組み込んだ成果物（`.Dockerfile` でビルドしたイメージ等）を
> 第三者に配布する場合**は、GPL-2.0-only のコードと Apache-2.0 のライブラリを
> 一体として頒布することになるため、事前に専門家へ確認してください。
> （本家も同じ依存構成であり、本フォーク固有の問題ではありません。）

## 実行時にダウンロードされるもの

以下は本リポジトリに含まれず、利用者の環境で起動時などに取得されます。それぞれの配布元の
ライセンス・利用規約に従ってください。

- Lavalink 本体（既定: `zRitsu/LL-binaries` の `Lavalink.jar`）と `application.yml`
- Lavalink プラグイン（youtube-source など。`application.yml` の設定による）
- JDK（Linux で `USE_JABBA` 有効時: jabba 経由の Azul Zulu）
- 公開 Lavalink サーバーリスト（`AUTO_DOWNLOAD_LAVALINK_SERVERLIST` 有効時）

外部サービス（Discord・YouTube・Spotify・Deezer・Last.fm など）の利用は、
各サービスの利用規約に従う必要があります。データの扱いは [`PRIVACY.md`](PRIVACY.md) を参照してください。
