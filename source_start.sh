#!/bin/bash --utf8

export PYTHONIOENCODING=utf8

# utils/others.py の RESTART_EXIT_CODE と合わせること。
RESTART_EXIT_CODE=75
# 再起動までの待機秒数。Discord のレート制限 (429) で終了した直後に再接続すると
# 再び制限を受けるため、ある程度空ける。
RESTART_DELAY=${RESTART_DELAY:-120}

stop_requested=0
trap 'stop_requested=1; kill $(jobs -pr) 2>/dev/null' SIGINT SIGTERM
trap 'kill $(jobs -pr) 2>/dev/null' EXIT

if [[ $OSTYPE == "msys" ]]; then
  VENV_PATH=venv/Scripts/activate
else
  VENV_PATH=venv/bin/activate
fi

if [ ! -d "venv" ]; then
  if [ -x "$(command -v py)" ]; then
    py -3 -m venv venv
  else
    python3 -m venv venv
  fi

  if [ ! -d "venv" ]; then
    echo "venvフォルダを作成できませんでした！Pythonが正しくインストールされ、PATHが通っているか確認してください。"
    sleep 45
    exit 1
  fi

  source $VENV_PATH
  pip install -r requirements.txt
else
  source $VENV_PATH
fi

#mkdir -p ./.logs

#touch "./.logs/run.log"

# ボットがレート制限などで再起動を要求して終了した場合 (終了コード RESTART_EXIT_CODE) だけ
# 再起動する。Ctrl+C や通常のエラー終了ではループを抜ける。
while true; do
  echo "ボットを起動しています（オンラインになったか確認してください）..."

  python main.py #2>&1 | tee ./.logs/run.log
  exit_code=$?

  if [ "$stop_requested" -eq 1 ] || [ "$exit_code" -ne "$RESTART_EXIT_CODE" ]; then
    break
  fi

  echo "ボットが再起動を要求しました。${RESTART_DELAY}秒後に再起動します（中止する場合は Ctrl+C）..."
  sleep "$RESTART_DELAY"

  if [ "$stop_requested" -eq 1 ]; then
    break
  fi
done

sleep 120s
