#!/bin/sh
# Run the tests in the container (scripts/linux/Dockerfile) as an ordinary user:
#   docker run --rm --init -v "$PWD:/src" ccgen-linux sh scripts/linux/test.sh [PYTEST ARGUMENTS]
set -eu
mkdir /home/tester/src
cd /src
tar cf - --exclude=./.git --exclude=./.venv --exclude=./build --exclude=./dist --exclude=./logs --exclude=__pycache__ \
    --exclude=./ccgen/utils/settings.json --exclude=./ccgen/utils/workflows.json . | tar xf - -C /home/tester/src
cd /home/tester/src
chown -R tester:tester /home/tester
exec runuser -u tester -- env HOME=/home/tester QT_QPA_PLATFORM=offscreen \
    dbus-run-session -- python3 -m pytest -q -p no:cacheprovider "$@"
