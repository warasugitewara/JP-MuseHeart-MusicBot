# 運用ガイド

常時稼働させるための方法をまとめています。設定項目は [設定リファレンス](configuration.md) を参照してください。

> 🔒 `.env` にはトークンが入っています。どの方法でも、`.env` は所有者だけが読める権限にしてください（Linux なら `chmod 600 .env`）。
> vim のスワップファイル（`.env.swp`）やバックアップにもトークンが残るので、不要になったら消してください。

---

## systemd（Linux）

`source_setup.sh` で venv を作ってから、ユニットを登録します。パスとユーザーは環境に合わせて変えてください。

```ini
# /etc/systemd/system/music-bot.service
[Unit]
Description=MuseHeart Music Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=musicbot
WorkingDirectory=/opt/JP-MuseHeart-MusicBot
ExecStart=/opt/JP-MuseHeart-MusicBot/venv/bin/python main.py
# .env を環境変数としても渡す（UPTIME_KUMA_PUSH_URL を有効にするため）
EnvironmentFile=/opt/JP-MuseHeart-MusicBot/.env
Environment=PYTHONUNBUFFERED=1
Restart=always
# Discord のレート制限（429）で終了した直後に再接続すると再び制限されるため、
# source_start.sh と同じく 120 秒空ける
RestartSec=120

NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

```shell
sudo systemctl daemon-reload
sudo systemctl enable --now music-bot
journalctl -u music-bot -f   # 「オンラインになりました」が Bot の台数分出れば起動完了
```

- ローカル Lavalink はボットの子プロセスなので、ボットと一緒に起動・停止します。
- `EnvironmentFile=` は複数行の値を扱えません。`.env` の値は 1 行で書いてください。

### 更新

```shell
sudo -u musicbot bash -c 'cd /opt/JP-MuseHeart-MusicBot && git pull --ff-only && venv/bin/pip install -r requirements.txt'
sudo systemctl restart music-bot
```

再起動すると再生中のプレイヤーは切れます。

---

## Docker

リポジトリの `.Dockerfile`（Python 3.13 + Java 17）でイメージを作れます。
`.env` はイメージに含めない設定（`.dockerignore`）なので、起動時にマウントします。

```shell
docker build -f .Dockerfile -t museheart-musicbot .

docker run -d --name museheart-musicbot --restart unless-stopped \
  -v /path/to/.env:/usr/src/app/.env:ro \
  -v museheart-data:/usr/src/app/local_database \
  museheart-musicbot
```

- `.env` は `--env-file` で渡さず、ファイルとしてマウントしてください。`--env-file` はクォートを取り除かないため、`DEFAULT_PREFIX='!!'` のような値がクォート付きで読まれます。
- `MONGO` を使わない場合、データは `local_database/` に保存されます。消えないようにボリュームに置いてください。
- RPC サーバー（`RUN_RPC_SERVER=true`）を使う場合は、`-p 8080:8080` で公開します（イメージでは `PORT=8080`）。
- Uptime Kuma を使う場合は、`-e UPTIME_KUMA_PUSH_URL='…'` で環境変数として渡します。

---

## Uptime Kuma 監視

[Uptime Kuma](https://github.com/louislam/uptime-kuma) の Push モニターを使ってボットの死活監視ができます。

1. Uptime Kuma で **Push** タイプのモニターを新規作成
2. 表示される Push URL をコピー（例: `https://status.example.com/api/push/xxxxxxxxxx?status=up&msg=OK&ping=`）
3. `UPTIME_KUMA_PUSH_URL` に設定してボットを再起動

```env
UPTIME_KUMA_PUSH_URL='https://status.example.com/api/push/xxxxxxxxxx?status=up&msg=OK&ping='
```

> ⚠️ この値は **環境変数からしか読まれません**。systemd（`EnvironmentFile=.env`）や Docker（`-e`）では効きますが、
> `source_start.sh` / `source_start_windows.bat` で起動する場合は `.env` に書いても無効です。

> 💡 モニターのハートビート間隔は **90秒以上** に設定することを推奨します（ボットは60秒ごとに送信します）。

---

## 複数 Bot の運用

1 つのプロセスで複数の Bot を動かす方法と、個別に止める方法は
[設定リファレンスの「複数の Bot を動かす」](configuration.md#複数の-bot-を動かす) を参照してください。

どのトークンがどの Bot かを確かめたいときは、トークンの先頭部分（最初の `.` まで）を base64 で復号すると Bot のユーザーID になります。
起動ログの `🟢 - 名前 - [ユーザーID] オンラインになりました。` と照らし合わせれば、トークン全体を表示せずに対応が分かります。
