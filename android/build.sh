#!/bin/bash
# Builds both apps in a throwaway container: android/build.sh  ->  android/out/roam.apk and robe.apk
#   ROAM_URL=https://roam.example.com ROBE_URL=https://robe.example.com   put the addresses in (else the app asks)
# The key that signs them is made at the first build, in android/.keystore (not in git): keep it, or a new build can't update the installed app.
set -euo pipefail
cd "$(dirname "$0")"
IMG="${IMG:-twin-android-build}"
docker image inspect "$IMG" >/dev/null 2>&1 || docker build -t "$IMG" build-env
mkdir -p .keystore out; chmod 700 .keystore
run() { docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e GRADLE_USER_HOME=/work/.gradle-home -e KEYSTORE=/work/.keystore/twin.keystore -e KEYSTORE_PASS="$(cat .keystore/pass)" -v "$PWD:/work" -w /work "$IMG" "$@"; }
[ -f .keystore/pass ] || (umask 077; head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' > .keystore/pass)
[ -f .keystore/twin.keystore ] || run sh -c 'keytool -genkeypair -keystore "$KEYSTORE" -storepass "$KEYSTORE_PASS" -keypass "$KEYSTORE_PASS" -alias twin -keyalg RSA -keysize 3072 -validity 12000 -dname "CN=Roam and Robe" >/dev/null 2>&1'
run gradle --no-daemon -q assembleRelease ${ROAM_URL:+-ProamUrl=$ROAM_URL} ${ROBE_URL:+-ProbeUrl=$ROBE_URL}
for a in roam robe; do cp app/build/outputs/apk/$a/release/app-$a-release.apk out/$a.apk; done
ls -la out
