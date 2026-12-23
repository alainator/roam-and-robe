#!/usr/bin/env python3
"""Makes images with a ComfyUI of your own (COMFYUI_URL, e.g. http://comfyui:8188). Optional: without it nothing here is used.

Standard library only. Talks to ComfyUI over its HTTP API, so it needs no access to the
container's folders. Every image is saved where --out says (default: ./comfy-out).

  comfy.py status
  comfy.py txt2img "prompt" [--size 1024x1024] [--n 4] [--seed N] [--steps 8]
  comfy.py sketch  "prompt" --image sketch.png [--control canny|raw|invert] [--strength 0.9]
  comfy.py edit    "instruction" --image a.png [--image b.png] [--steps 4]
  comfy.py run     workflow_api.json            (any workflow saved in API format)

txt2img and sketch use Z-Image Turbo; sketch adds its union ControlNet so the picture follows
the lines of the given image. edit uses FLUX.2 klein 4B, which repaints a given image by
instruction and can take a second image as a reference.
"""
import argparse, json, os, random, sys, time, uuid
import urllib.error, urllib.parse, urllib.request

URL = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")

Z_UNET, Z_CLIP, Z_VAE = "z_image_turbo_bf16.safetensors", "qwen_3_4b.safetensors", "ae.safetensors"
Z_CONTROL = "Z-Image-Turbo-Fun-Controlnet-Union.safetensors"
K_UNET, K_CLIP, K_VAE = "flux-2-klein-4b-fp8.safetensors", "qwen_3_4b.safetensors", "flux2-vae.safetensors"


def http(path, data=None, headers=None, timeout=60):
    req = urllib.request.Request(URL + path, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(path):
    return json.loads(http(path))


def upload(path):
    """Send a local image to ComfyUI's input folder; return the name it was stored under."""
    with open(path, "rb") as f:
        blob = f.read()
    name = f"cg_{uuid.uuid4().hex[:8]}_{os.path.basename(path)}"
    b = "----comfygen" + uuid.uuid4().hex
    body = (
        f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + blob + (
        f'\r\n--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{b}--\r\n'
    ).encode()
    out = json.loads(http("/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"}))
    return out["name"]


def z_base(g, prompt, seed, steps):
    g["unet"] = {"class_type": "UNETLoader", "inputs": {"unet_name": Z_UNET, "weight_dtype": "default"}}
    g["clip"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": Z_CLIP, "type": "lumina2", "device": "default"}}
    g["vae"] = {"class_type": "VAELoader", "inputs": {"vae_name": Z_VAE}}
    g["pos"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": prompt}}
    g["neg"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos", 0]}}
    g["shift"] = {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 3.0}}
    g["sample"] = {"class_type": "KSampler", "inputs": {
        "model": ["shift", 0], "positive": ["pos", 0], "negative": ["neg", 0], "latent_image": ["latent", 0],
        "seed": seed, "steps": steps, "cfg": 1.0, "sampler_name": "res_multistep", "scheduler": "simple", "denoise": 1.0}}
    g["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}}


def wf_txt2img(a, seed):
    w, h = a.size
    g = {}
    z_base(g, a.prompt, seed, a.steps)
    g["latent"] = {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}}
    g["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "comfy-gen/txt2img"}}
    return g


def wf_sketch(a, seed, image_name):
    g = {}
    z_base(g, a.prompt, seed, a.steps)
    g["load"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    g["fit"] = {"class_type": "ImageScaleToMaxDimension", "inputs": {
        "image": ["load", 0], "upscale_method": "lanczos", "largest_size": a.max_side}}
    if a.control == "canny":
        g["ctl"] = {"class_type": "Canny", "inputs": {"image": ["fit", 0], "low_threshold": a.canny[0], "high_threshold": a.canny[1]}}
    elif a.control == "invert":
        g["ctl"] = {"class_type": "ImageInvert", "inputs": {"image": ["fit", 0]}}
    else:
        g["ctl"] = {"class_type": "ImageScaleToMaxDimension", "inputs": {
            "image": ["fit", 0], "upscale_method": "lanczos", "largest_size": a.max_side}}
    g["size"] = {"class_type": "GetImageSize", "inputs": {"image": ["ctl", 0]}}
    g["latent"] = {"class_type": "EmptySD3LatentImage", "inputs": {"width": ["size", 0], "height": ["size", 1], "batch_size": 1}}
    g["patch"] = {"class_type": "ModelPatchLoader", "inputs": {"name": Z_CONTROL}}
    g["cn"] = {"class_type": "QwenImageDiffsynthControlnet", "inputs": {
        "model": ["unet", 0], "model_patch": ["patch", 0], "vae": ["vae", 0], "image": ["ctl", 0], "strength": a.strength}}
    g["shift"]["inputs"]["model"] = ["cn", 0]
    g["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "comfy-gen/sketch"}}
    if a.keep_control:
        g["savectl"] = {"class_type": "SaveImage", "inputs": {"images": ["ctl", 0], "filename_prefix": "comfy-gen/control"}}
    return g


def wf_edit(a, seed, image_names):
    g = {}
    g["unet"] = {"class_type": "UNETLoader", "inputs": {"unet_name": K_UNET, "weight_dtype": "default"}}
    g["clip"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": K_CLIP, "type": "flux2", "device": "default"}}
    g["vae"] = {"class_type": "VAELoader", "inputs": {"vae_name": K_VAE}}
    g["pos0"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": a.prompt}}
    g["neg0"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos0", 0]}}
    pos, neg = ["pos0", 0], ["neg0", 0]
    for i, name in enumerate(image_names):
        g[f"load{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[f"fit{i}"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [f"load{i}", 0], "upscale_method": "lanczos", "megapixels": a.megapixels, "resolution_steps": 1}}
        g[f"enc{i}"] = {"class_type": "VAEEncode", "inputs": {"pixels": [f"fit{i}", 0], "vae": ["vae", 0]}}
        g[f"rp{i}"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": pos, "latent": [f"enc{i}", 0]}}
        g[f"rn{i}"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": neg, "latent": [f"enc{i}", 0]}}
        pos, neg = [f"rp{i}", 0], [f"rn{i}", 0]
    g["size"] = {"class_type": "GetImageSize", "inputs": {"image": ["fit0", 0]}}
    g["latent"] = {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": ["size", 0], "height": ["size", 1], "batch_size": 1}}
    g["sigmas"] = {"class_type": "Flux2Scheduler", "inputs": {"steps": a.steps, "width": ["size", 0], "height": ["size", 1]}}
    g["guider"] = {"class_type": "CFGGuider", "inputs": {"model": ["unet", 0], "positive": pos, "negative": neg, "cfg": 1.0}}
    g["noise"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
    g["sampler"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}}
    g["sample"] = {"class_type": "SamplerCustomAdvanced", "inputs": {
        "noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["sampler", 0], "sigmas": ["sigmas", 0], "latent_image": ["latent", 0]}}
    g["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}}
    g["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "comfy-gen/edit"}}
    return g


def submit(graph):
    body = json.dumps({"prompt": graph, "client_id": "comfy-gen"}).encode()
    try:
        return json.loads(http("/prompt", body, {"Content-Type": "application/json"}))["prompt_id"]
    except urllib.error.HTTPError as e:
        sys.exit("ComfyUI refused the workflow:\n" + e.read().decode()[:3000])


def wait(pid, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        h = get_json("/history/" + pid)
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                msgs = [m[1] for m in st.get("messages", []) if m[0] == "execution_error"]
                sys.exit("Generation failed:\n" + json.dumps(msgs, indent=1)[:3000])
            if st.get("completed"):
                return h[pid]
        time.sleep(1)
    sys.exit(f"Timed out after {timeout}s waiting for job {pid}")


def collect(hist, out_dir, stem):
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for node, out in hist.get("outputs", {}).items():
        for im in out.get("images", []):
            q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
            data = http("/view?" + q, timeout=120)
            tag = "" if node in ("save",) else f"-{node}"
            p = os.path.join(out_dir, f"{stem}{tag}-{len(paths):02d}{os.path.splitext(im['filename'])[1]}")
            with open(p, "wb") as f:
                f.write(data)
            paths.append(p)
    return paths


def size(s):
    w, h = s.lower().split("x")
    return int(w), int(h)


def main():
    p = argparse.ArgumentParser(prog="comfy-gen", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")

    def common(sp, steps):
        sp.add_argument("prompt")
        sp.add_argument("--n", type=int, default=1, help="how many variations (different seeds)")
        sp.add_argument("--seed", type=int, help="first seed; omitted = random")
        sp.add_argument("--steps", type=int, default=steps)
        sp.add_argument("--out", default="comfy-out", help="folder to save into")
        sp.add_argument("--name", help="file name stem; default is the command and a timestamp")
        sp.add_argument("--timeout", type=int, default=900)

    t = sub.add_parser("txt2img"); common(t, 8)
    t.add_argument("--size", type=size, default=(1024, 1024), help="WxH, e.g. 1344x768")
    s = sub.add_parser("sketch"); common(s, 8)
    s.add_argument("--image", required=True, help="the drawing whose lines the picture should follow")
    s.add_argument("--control", choices=["canny", "raw", "invert"], default="canny",
                   help="canny: find edges in any picture (default). raw: the image is already white lines on black. invert: black lines on white")
    s.add_argument("--strength", type=float, default=0.9, help="0 ignores the drawing, 1 follows it closely")
    s.add_argument("--canny", type=float, nargs=2, default=(0.1, 0.32), metavar=("LOW", "HIGH"))
    s.add_argument("--max-side", type=int, default=1024)
    s.add_argument("--keep-control", action="store_true", help="also save the line image that was used")
    e = sub.add_parser("edit"); common(e, 4)
    e.add_argument("--image", action="append", required=True, help="image to repaint; give twice to add a reference")
    e.add_argument("--megapixels", type=float, default=1.0)
    r = sub.add_parser("run")
    r.add_argument("workflow"); r.add_argument("--out", default="comfy-out"); r.add_argument("--name"); r.add_argument("--timeout", type=int, default=1800)
    a = p.parse_args()

    try:
        stats = get_json("/system_stats")
    except Exception as ex:
        sys.exit(f"ComfyUI is not answering at {URL} ({ex}).\n"
                 "Is COMFYUI_URL right, and is ComfyUI running?")

    if a.cmd == "status":
        d = stats["devices"][0]
        q = get_json("/queue")
        print(f"ComfyUI {stats['system'].get('comfyui_version')} at {URL}")
        print(f"GPU: {d['name']}; free {d['vram_free'] // 2**20} of {d['vram_total'] // 2**20} MiB")
        print(f"Queue: {len(q.get('queue_running', []))} running, {len(q.get('queue_pending', []))} waiting")
        for kind in ("diffusion_models", "text_encoders", "vae", "model_patches", "checkpoints", "loras"):
            try:
                print(f"{kind}: {', '.join(get_json('/models/' + kind)) or '(none)'}")
            except Exception:
                pass
        return

    stem = getattr(a, "name", None) or f"{a.cmd}-{time.strftime('%Y%m%d-%H%M%S')}"
    if a.cmd == "run":
        with open(a.workflow) as f:
            graph = json.load(f)
        if "nodes" in graph:
            sys.exit("This file is in the editor's format. Export it from ComfyUI with 'Export (API)'.")
        for pth in collect(wait(submit(graph), a.timeout), a.out, stem):
            print(pth)
        return

    names = [upload(x) for x in ([a.image] if a.cmd == "sketch" else a.image)] if a.cmd in ("sketch", "edit") else []
    seed0 = a.seed if a.seed is not None else random.randrange(2**48)
    for i in range(a.n):
        seed = seed0 + i
        graph = {"txt2img": lambda: wf_txt2img(a, seed), "sketch": lambda: wf_sketch(a, seed, names[0]),
                 "edit": lambda: wf_edit(a, seed, names)}[a.cmd]()
        t0 = time.time()
        for pth in collect(wait(submit(graph), a.timeout), a.out, f"{stem}-s{seed}"):
            print(f"{pth}  (seed {seed}, {time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
