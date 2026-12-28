r"""Pictures and short video clips from words, made on this PC with ComfyUI (Z-Image Turbo; Wan 2.2 5B for video). The agent only leaves a wish (ask); the coordinator makes the picture
when the language model is out of the graphics card. ComfyUI is a separate program: started here, spoken to on 127.0.0.1 only, ended after each one.
usage: picture.py ask [video] [tall|wide|square] WORDS | picture.py --check"""
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard

HOME = os.path.join(guard.APP, "programs", "comfyui", "ComfyUI_windows_portable")
MODELS = {"diffusion_models": "z_image_turbo_int8_convrot.safetensors", "text_encoders": "qwen_3_4b_fp8_mixed.safetensors", "vae": "ae.safetensors"}
VIDEO = {"diffusion_models": "wan2.2_ti2v_5B_fp16.safetensors", "text_encoders": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "vae": "wan2.2_vae.safetensors"}
WISH, MADE = os.path.join(guard.DATA, "picture.json"), os.path.join(guard.DATA, "made")
SHAPES = {"square": (1024, 1024), "tall": (832, 1216), "wide": (1216, 832)}
CLIPS = {"square": (640, 640), "tall": (480, 832), "wide": (832, 480)}  # 49 pictures at 24 a second, 2 seconds: measured here with wide, 89 s, 7.5 GB of the card
PORT, HOT, MINUTES = 8188, 84, 15
KEEP_HOURS = 24  # what the user does not save is deleted then


def ready(video=False):
    return all(os.path.isfile(os.path.join(HOME, "ComfyUI", "models", k, v)) for k, v in (VIDEO if video else MODELS).items())


def ask(words):
    words = " ".join(words).split() or [""]  # he may put it all between quotation marks
    video = words[0].lower() == "video"
    if video:
        words = words[1:] or [""]
    if not ready(video):
        return "Not possible: the %s is not installed." % ("video maker" if video else "picture program")
    shape = words.pop(0).lower() if words[0].lower() in SHAPES else "wide" if video else "square"
    text = " ".join(words)[:2000]
    if not text:
        return "Not possible: describe the %s." % ("clip" if video else "picture")
    with open(WISH, "w", encoding="utf-8") as f:
        json.dump(dict({"text": text, "shape": shape}, **({"video": True} if video else {})), f)
    return "It will be made as soon as you have ended your answer, and then stands in the chat by itself. Do not wait for it."


def graph(text, shape, seed):
    """ComfyUI's own recipe for this model (image_z_image_turbo.json), as its interface wants it."""
    n = lambda kind, **inputs: {"class_type": kind, "inputs": inputs}
    w, h = SHAPES[shape]
    return {"1": n("UNETLoader", unet_name=MODELS["diffusion_models"], weight_dtype="default"), "2": n("CLIPLoader", clip_name=MODELS["text_encoders"], type="lumina2", device="default"),
            "3": n("VAELoader", vae_name=MODELS["vae"]), "4": n("ModelSamplingAuraFlow", model=["1", 0], shift=3), "5": n("CLIPTextEncode", clip=["2", 0], text=text), "6": n("ConditioningZeroOut", conditioning=["5", 0]),
            "7": n("EmptySD3LatentImage", width=w, height=h, batch_size=1),
            "8": n("KSampler", model=["4", 0], positive=["5", 0], negative=["6", 0], latent_image=["7", 0], seed=seed, steps=8, cfg=1, sampler_name="res_multistep", scheduler="simple", denoise=1),
            "9": n("VAEDecode", samples=["8", 0], vae=["3", 0]), "10": n("SaveImage", images=["9", 0], filename_prefix="picture")}


def film(text, shape, seed):
    """The same for a clip (video_wan2_2_5B_ti2v.json), from words only."""
    n = lambda kind, **inputs: {"class_type": kind, "inputs": inputs}
    w, h = CLIPS[shape]
    return {"1": n("UNETLoader", unet_name=VIDEO["diffusion_models"], weight_dtype="default"), "2": n("CLIPLoader", clip_name=VIDEO["text_encoders"], type="wan", device="default"),
            "3": n("VAELoader", vae_name=VIDEO["vae"]), "4": n("ModelSamplingSD3", model=["1", 0], shift=8), "5": n("CLIPTextEncode", clip=["2", 0], text=text), "6": n("CLIPTextEncode", clip=["2", 0], text="blurry, distorted, text, watermark, static picture"),
            "7": n("Wan22ImageToVideoLatent", vae=["3", 0], width=w, height=h, length=49, batch_size=1),
            "8": n("KSampler", model=["4", 0], positive=["5", 0], negative=["6", 0], latent_image=["7", 0], seed=seed, steps=20, cfg=5, sampler_name="uni_pc", scheduler="simple", denoise=1),
            "9": n("VAEDecode", samples=["8", 0], vae=["3", 0]), "10": n("CreateVideo", images=["9", 0], fps=24), "11": n("SaveVideo", video=["10", 0], filename_prefix="clip", format="auto", codec="auto")}


def web(path, body=None):
    r = urllib.request.Request("http://127.0.0.1:%d/%s" % (PORT, path), json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=10) as f:
        return json.loads(f.read())


def heat():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        return int(r.stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return 0


def make(wish, environment, stop):
    """The finished picture's path; RuntimeError says why there is none. stop(): true when it has to end at once."""
    work = os.path.join(guard.DATA, "comfyui")
    for x in ("out", "temp", "user"):
        os.makedirs(os.path.join(work, x), exist_ok=True)
    os.makedirs(MADE, exist_ok=True)
    with open(os.path.join(guard.DATA, "picture.log"), "w") as log:
        p = subprocess.Popen([os.path.join(HOME, "python_embeded", "python.exe"), "-s", os.path.join(HOME, "ComfyUI", "main.py"), "--listen", "127.0.0.1", "--port", str(PORT), "--disable-auto-launch", "--offline",
                              "--disable-all-custom-nodes", "--disable-metadata", "--database-url", "sqlite:///:memory:", "--output-directory", os.path.join(work, "out"), "--temp-directory", os.path.join(work, "temp"), "--user-directory", os.path.join(work, "user")],
                             cwd=HOME, env=dict(environment, HF_HUB_OFFLINE="1"), stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        end, job, hottest = time.time() + 60 * MINUTES, None, 0
        while True:
            now = heat()
            hottest = max(hottest, now)
            if p.poll() is not None:
                raise RuntimeError("the picture program ended, see data\\picture.log")
            if now >= HOT:
                raise RuntimeError("the graphics card got too hot (%d degrees), so I stopped" % now)
            if time.time() > end or stop():
                raise RuntimeError("it was stopped")
            try:
                if not job:
                    web("system_stats")
                    job = web("prompt", {"prompt": (film if wish.get("video") else graph)(wish["text"], wish["shape"], random.randrange(2 ** 48))})["prompt_id"]
                done = web("history/" + job).get(job)
            except urllib.error.HTTPError as e:
                raise RuntimeError("the picture program refused the job: " + e.read().decode("utf-8", "replace")[:300])
            except OSError:
                done = None  # still starting, or busy
            if done:
                images = [i for o in done.get("outputs", {}).values() for i in o.get("images", [])]
                if not images:
                    raise RuntimeError("the picture program made nothing, see data\\picture.log")
                path = os.path.join(MADE, "%d.%s" % (time.time_ns() // 1000000, "mp4" if wish.get("video") else "png"))
                with open(path[:-3] + "txt", "w", encoding="utf-8") as f:
                    f.write(wish["text"])
                shutil.move(os.path.join(work, "out", images[0]["subfolder"], images[0]["filename"]), path)
                return path, hottest
            time.sleep(1)
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        p.wait()


def sweep():
    """Deletes what was made more than KEEP_HOURS ago and not saved; what the user saved lies in the folder "saved", which this never enters."""
    for path in glob.glob(os.path.join(MADE, "*.*")):
        stem = os.path.basename(path).split(".")[0]
        if stem.isdigit() and int(stem) < (time.time() - KEEP_HOURS * 3600) * 1000:
            try:
                os.remove(path)
            except OSError:
                pass  # being shown or gone already; the next round takes it


def keep(name):
    """Saves a picture for good; an error, or None."""
    if not re.fullmatch(r"\d{1,15}\.(png|mp4)", name) or not os.path.isfile(os.path.join(MADE, name)):
        return "That picture is saved already, or gone."
    os.makedirs(os.path.join(MADE, "saved"), exist_ok=True)
    for x in (name, name[:-3] + "txt"):
        if os.path.exists(os.path.join(MADE, x)):
            os.replace(os.path.join(MADE, x), os.path.join(MADE, "saved", x))


def made(since):
    """[(ms, name, words, saved)] of the pictures and clips made after since."""
    sweep()
    out = []
    for path in [x for d in (MADE, os.path.join(MADE, "saved")) for e in ("png", "mp4") for x in glob.glob(os.path.join(d, "*." + e))]:
        saved = os.path.basename(os.path.dirname(path)) == "saved"
        stem = os.path.basename(path)[:-4]
        if stem.isdigit() and int(stem) > since:
            try:
                with open(path[:-3] + "txt", encoding="utf-8") as f:
                    out.append((int(stem), os.path.basename(path), f.read(), saved))
            except OSError:
                out.append((int(stem), os.path.basename(path), "", saved))
    return out


def instructions():
    video = """
## Video clips

`python "%s" ask video WORDS` makes a silent clip of 2 seconds the same way (wide unless tall or square follows "video"). Say what moves and how. Only when the user asks for a video or clip.
""" % os.path.abspath(__file__) if ready(True) else ""
    return video + ("""
## Pictures

You can have a picture made: `python "%s" ask WORDS`, with tall, wide or square as the first word if the shape matters.
- Describe it in full, in English, in plain words without quotation marks: what is seen, where, the light, the angle, and the style (for realism: a candid photograph, natural light, fine detail, blurred background).
- Everything you name is painted: never mention a camera or a lens unless one should be seen.
- It is made after your answer and then stands in the chat by itself. So ask for it once, say in one short sentence what you asked for, and end. You do not see it; do not claim how it turned out.
""" % os.path.abspath(__file__) if ready() else "")


def check():
    import tempfile
    global WISH, MADE, KEEP_HOURS, ready
    g = graph("a dog", "wide", 5)
    assert all(v[0] in g for x in g.values() for v in x["inputs"].values() if isinstance(v, list)) and g["7"]["inputs"]["width"] == 1216
    with tempfile.TemporaryDirectory() as d:
        WISH, MADE, was = os.path.join(d, "w"), d, ready
        ready = lambda video=False: True
        assert "as soon as" in ask(["tall", "a", " dog"]) and json.load(open(WISH)) == {"text": "a dog", "shape": "tall"} and "as soon as" in ask(["Wide a dog"]) and json.load(open(WISH)) == {"text": "a dog", "shape": "wide"} and ask(["tall"]).startswith("Not possible") and "ask WORDS" in instructions() and "ask video WORDS" in instructions()
        assert "as soon as" in ask(["video", "a dog"]) and json.load(open(WISH)) == {"text": "a dog", "shape": "wide", "video": True} and ask(["video"]).startswith("Not possible")
        f5 = film("a dog", "tall", 5)
        assert all(v[0] in f5 for x in f5.values() for v in x["inputs"].values() if isinstance(v, list)) and f5["7"]["inputs"]["height"] == 832
        ready = lambda video=False: False
        assert ask(["x"]).startswith("Not possible") and instructions() == ""
        ready = was
        now = int(time.time() * 1000)
        old, new, kept = now - KEEP_HOURS * 3600000 - 1000, now - KEEP_HOURS * 3600000 + 60000, now - 5
        for x in (old, new, kept):
            for end in ("png", "txt"):
                with open(os.path.join(d, "%d.%s" % (x, end)), "w") as f:
                    f.write("dog")
        assert keep("%d.png" % kept) is None and keep("%d.png" % kept) and keep("../w") and keep("1.png")
        assert made(0) == [(new, "%d.png" % new, "dog", False), (kept, "%d.png" % kept, "dog", True)] and made(new) == made(0)[1:]
        assert not glob.glob(os.path.join(d, "%d.*" % old)) and os.path.exists(WISH)
        for end in ("mp4", "txt"):
            with open(os.path.join(d, "%d.%s" % (now, end)), "w") as f:
                f.write("run")
        assert made(kept) == [(now, "%d.mp4" % now, "run", False)]
        KEEP_HOURS = -1  # everything is too old now
        assert [x[3] for x in made(0)] == [True] and not glob.glob(os.path.join(d, "%d.*" % new))
    print("picture.py OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a == ["--check"]:
        check()
    elif len(a) > 1 and a[0] == "ask":
        print(ask(a[1:]))
    else:
        sys.exit(__doc__)
