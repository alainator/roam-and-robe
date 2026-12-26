# Installing it
You need Docker with Compose. In this folder:

```
cp .env.example .env          # pick the parts in COMPOSE_PROFILES
docker compose up -d --build
docker compose logs roam robe | grep "Setup code"
```
Open `http://<this machine>:8080` (roam) and `:8081` (robe), type the setup code and choose a password. The two apps work alone and together, with and without the worker.

| Part (profile) | What it is for | Needs |
|---|---|---|
| `roam`, `robe` | the apps | nothing |
| `worker` | forecasts, places on the map, photos, cut-outs; with Claude: research, packing lists, trip ideas, clothes from photos | for Claude: `docker compose exec worker claude auth login`, or `ANTHROPIC_API_KEY` |
| `browser` | prices of flights, hotels and shops, and everything that is looked up on the web | `BROWSER_URL=http://browser:8931/mcp`, and 4 GB of memory |

What isn't set up is off, and the apps don't show it. `docker compose exec worker python3 /app/runner/hello.py --once` prints what works; `... /app/worker/worker.py plan` prints when everything runs next.

- **Back up** the volumes `roam-and-robe_roam_data` and `roam-and-robe_robe_data`. The others can be made again.
- **From outside your home**: use a VPN, or a reverse proxy with https in front. The password login stays on in this file.
- **Docker says "all predefined address pools have been fully subnetted"**: give the two networks addresses of their own in a `compose.override.yaml` (`networks: {inside: {ipam: {config: [{subnet: <a free range>}]}}, browsing: ...}`).
- **Photos of your trips**: Roam, More, What's connected takes the address of your Immich and a key with only `asset.read` and `asset.view`. Set `OLLAMA_URL` and `VISION_MODEL`, and a model of your own looks at them. If you choose Claude instead, small copies of the photos go to Claude, without those where Immich recognized people.
- **What leaves your machine**: names of cities, places and dishes to OpenStreetMap, Open-Meteo and Wikipedia; the position of your home and of your trips to Open-Meteo for the weather, and with the timeline on, a spot rounded to about 10 km when you're away from home; the names of what you said yes to in your photos, to Claude when it writes a guide; what a check is about, with what you wrote about yourself, to Claude; pushes to the ntfy server you chose.
- **Better cut-outs**: the model BiRefNet general as `birefnet-general.onnx` (973 MB, for example from the releases of github.com/danielgatis/rembg) in the folder `MODELS`. Without it, photos on an even background are cut out well, others stay as they are.

# Several stacks
For a reverse proxy with a login of its own, or when browser and apps are to be updated on their own:
- **app-browser**: the shared Chrome, its web screen and the connector. Its health check starts Chrome again when it was closed.
- **app-roam**, **app-robe**: the app (image from `app.Dockerfile`, `LOGIN=proxy`, **no published port**: only the proxy may reach it) and its worker (`worker.yaml` goes into the stack's `compose.yaml`). Both workers use the image `home-worker` (`docker build -f worker/Dockerfile -t home-worker .` from the repo's root).

Before the first start: `docker volume create home_worker_shared` and `home_worker_claude` (owner 1000), the network of your proxy (`PROXY_NETWORK`), and in each stack `secrets/runner.key` (the same key as `runner.key` in the data folder of both apps) and `secrets/ntfy_topic` (may be empty). `browser_net` is made by app-browser.
ComfyUI in a network of its own: add that network to the worker of app-robe and set `COMFYUI_URL`.
