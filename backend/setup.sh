#!/bin/sh
# venv 구성 + 의존성 설치 (python3.10+ 필요).
cd "$(dirname "$0")" || exit 1
PY="${PYTHON:-python3.10}"
"$PY" -m venv --without-pip .venv 2>/dev/null || "$PY" -m venv .venv
. .venv/bin/activate
if ! python -m pip --version >/dev/null 2>&1; then
	curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py && python /tmp/get-pip.py
fi
pip install -r requirements.txt
echo "done. run: ./run.sh"
