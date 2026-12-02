# wavelink（ベンダリング・改変版）

このディレクトリは [PythonistaGuild/Wavelink](https://github.com/PythonistaGuild/Wavelink)
**0.9.15**（MIT License, Copyright (c) 2019-2021 PythonistaGuild）を同梱したものです。
各ファイル先頭の MIT ライセンス表示は、MIT の条件に従い保持しています。

なお `backoff.py` は [Rapptz/discord.py](https://github.com/Rapptz/discord.py) 由来のコードです
（MIT License, Copyright (c) 2015-2019 Rapptz。ファイル先頭に表示を保持）。

## 改変について

本家 MuseHeart-MusicBot および本フォークで、以下のような改変を加えています。
**上流の Wavelink 0.9.15 とは挙動が異なるため、ここで起きた問題を上流に報告しないでください。**

- Lavalink v4 の REST API / セッション再開への対応（`node.py`, `player.py`, `websocket.py`）
- ノード接続時の情報取得・再試行の変更
- ログ・例外メッセージの日本語化（本フォーク）
- poToken 自動取得機構（AGPL-3.0 のコードに依存していた）の削除（本フォーク、2026-10）

上流の Wavelink はその後メジャーバージョンを重ねており、0.9.x 系はサポートされていません。
このディレクトリは事実上の独自フォークとして保守しており、上流への追従は行っていません。
変更履歴は `git log -- wavelink/` を参照してください。
