# Roam and Robe for Android

Two small apps from one project: each is a window onto your own server, plus what a browser can't do.
Roam keeps a **timeline**: GPS runs only while you move (the phone's motion sensor wakes it), the points go to your own server with your sign-in, and to no map service. The one thing made of them that leaves: when you're away from home and also use Robe, a spot rounded to about 10 km, to ask Open-Meteo for the weather there. Robe talks to the Bluetooth **tape measure**.

They are windows onto **your** server: without one of your own (see the repo's README) they show nothing. At the first start they ask for its address. Use https wherever you can: with plain http, others in the same network can read along.

Ready-made ones are under Releases. Allow your browser or file manager to install apps, then open the file. Updates don't come by themselves. They hold Google's library for passkeys (see [THIRD-PARTY.md](../THIRD-PARTY.md)).

`./build.sh` builds both in a container into `out/` (needs Docker). With `ROAM_URL=… ROBE_URL=…` the addresses are in already, else the app asks once. Keep `.keystore/`: only a build signed with the same key can update an installed app. The ones under Releases have another key than yours: to change from one to the other, uninstall first (points that wait on the phone are lost; what your server has stays). Install: `adb install out/roam.apk`, or copy the file to the phone and open it.

**Passkeys** in the app: Android has to find a file on the address of your sign-in that names the two apps. Put it at `https://<your sign-in>/.well-known/assetlinks.json`, reachable from outside and without a redirect:
`[{"relation": ["delegate_permission/common.handle_all_urls", "delegate_permission/common.get_login_creds"], "target": {"namespace": "android_app", "package_name": "app.roam.travel", "sha256_cert_fingerprints": ["<of your key: keytool -list -v>"]}}]`, and the same for `app.robe.wardrobe`. Roam hands out its `data/assetlinks.json` there, if your proxy sends that one path to it. Without it, sign in with a password or a code.

The apps under Releases are signed with the key
`08:8C:44:E0:9E:9B:93:66:C1:7F:C2:85:D7:96:47:45:99:36:8F:4F:57:9E:85:D0:A0:14:B6:ED:BA:BC:C4:90`
