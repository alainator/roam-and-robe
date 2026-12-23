#!/bin/bash
# Runs inside the Chrome container every 30 seconds (compose healthcheck). When the window was closed, or opened again without its debugging port, the right
# one is started, the way the container does it itself. So nobody outside needs control over Docker.
up() { curl -s -m 4 http://127.0.0.1:9222/json/version | grep -q '"Browser"'; }
up && exit 0
sleep 3; up && exit 0     # (it was only just starting)
# A lock from an earlier container (its name is in it) keeps Chrome from opening the profile: it only shows a message then.
lock=/config/chrome-profile/SingletonLock; owner=$(readlink $lock 2>/dev/null)
if [ -n "$owner" ] && { [ "${owner%-*}" != "$(hostname)" ] || ! kill -0 "${owner##*-}" 2>/dev/null; }; then
  pkill xmessage; sleep 1; rm -f /config/chrome-profile/Singleton*
fi
with-contenv s6-setuidgid abc bash -c 'cd /config && exec setsid wrapped-chrome $CHROME_CLI' >/dev/null 2>&1 &
for _ in 1 2 3 4 5 6 7 8; do sleep 2; up && exit 0; done
exit 1
