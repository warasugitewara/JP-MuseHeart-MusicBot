# ベースイメージはDebian 12 (bookworm) を明示的に指定する。
# タグが指すDebianのバージョンが変わった際に、下でコピーするJREとglibcの
# バージョンが噛み合わなくなるのを防ぐため。
#
# Python 3.10 は 2026-10 にサポート終了 (EOL) し、yt-dlp (2026.10.21〜)、tornado (6.6〜)、
# pymongo などの最新版が Python 3.11 以上を要求するようになった。3.10 のままだと
# pip がこれらを古い版で止めてしまい、特に yt-dlp は YouTube 側の変更に追従できなくなる。
FROM python:3.13-slim-bookworm

# Lavalinkの起動にはJava 17以上が必要（utils/music/local_lavalink.py の
# validate_java が17未満を弾く）。
# 以前は openjdk:11-jdk-slim からコピーしていたが、Java 11では要件を満たさず、
# かつ openjdk イメージ自体が非推奨化されタグも削除されているためビルドできない。
# Ubuntu 22.04ベース (glibc 2.35) のJREをbookworm (glibc 2.36) 上で使う。
COPY --from=eclipse-temurin:17-jre-jammy /opt/java/openjdk /opt/java/openjdk

ENV JAVA_HOME=/opt/java/openjdk \
    PYTHONUNBUFFERED=1 \
    PORT=8080

RUN update-alternatives --install /usr/bin/java java /opt/java/openjdk/bin/java 1

WORKDIR /usr/src/app

# git は実行時にも使う (コミット表示・update コマンド)。gcc はホイールのない依存のビルド用。
RUN apt-get update \
&& apt-get install -y --no-install-recommends gcc git \
&& apt-get clean \
&& rm -rf /var/lib/apt/lists/*

# 依存関係のレイヤをソースより先に作り、ソースだけを変更した際に
# pip install が毎回やり直されないようにする。
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "/usr/src/app/main.py"]

# web_app.py は PORT 環境変数のポートで待ち受ける (未設定時は80)。
EXPOSE 8080
