"""Text-to-image on CPU: SDXL Turbo (OpenVINO int8) through optimum-intel, decoded with the tiny TAESDXL VAE.

The full SDXL VAE takes ~60 s per image on a 4-core CPU; TAESDXL decodes in under a second with the same look
for line drawings. Measured on a 4 vCPU runner: load ~50 s (first run compiles, later runs use CACHE_DIR),
first image ~30-50 s, warm images ~5 s each.

job = {"engine": "sdxl_turbo", "model": <folder>, "steps": int, "threads": int, "size": [w, h]?,
       "items": [{"id", "prompt", "negative", "seed", "width", "height", "out", "steps"?, "guidance"?,
                  "init"?, "strength"?}]}
An item's own steps/guidance override the job's; the negative prompt only counts when guidance > 1.
"size" other than 512x512 reshapes the model for that size before it is compiled (its own compile cache).
An item with "paste" {"bg", "char", "spec", "save"} first pastes the cut-out character (char, a PNG with
transparency) into bg (a picture drawn earlier in this job or before), saves it as save and uses it as "init",
so a redraw with the character needs one model load. An item with "init" (a picture file) is drawn from that
picture (image-to-image); "strength" 0..1 says how
much may change. The image-to-image pipeline shares the loaded model parts, so it costs no extra memory.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, main  # noqa: E402

MAIN_REPO = "sdxl-turbo-openvino-int8"
TAESD_REPO = "taesdxl-openvino"


def find_dirs(model: str) -> tuple[str, str | None]:
    """The model folder holds either the pipeline itself or one sub-folder per downloaded repo."""
    main_dir = model if os.path.exists(os.path.join(model, "model_index.json")) else os.path.join(model, MAIN_REPO)
    if not os.path.exists(os.path.join(main_dir, "model_index.json")):
        raise FileNotFoundError("model files missing: " + main_dir)
    tae = None
    for cand in (os.path.join(model, TAESD_REPO), os.path.join(os.path.dirname(model), TAESD_REPO)):
        xml = os.path.join(cand, "vae_decoder", "openvino_model.xml")
        if os.path.exists(xml):
            tae = xml
            break
    return main_dir, tae


def to_image(x):
    import numpy as np
    from PIL import Image
    x = np.asarray(x, dtype=np.float32)
    if x.min() < -0.2:          # TAESD returns about -1..1
        x = x / 2 + 0.5
    return Image.fromarray((np.clip(x[0].transpose(1, 2, 0), 0, 1) * 255).round().astype("uint8"))


def run(job: dict) -> None:
    import numpy as np
    threads = int(job.get("threads") or 0)
    if threads:
        os.environ.setdefault("OMP_NUM_THREADS", str(threads))
    import openvino as ov
    import torch
    from optimum.intel.openvino.modeling_diffusion import OVStableDiffusionXLPipeline
    if threads:
        torch.set_num_threads(threads)
    model = job["model"]
    main_dir, tae_xml = find_dirs(model)
    cache = os.path.join(model, ".ov_cache")
    os.makedirs(cache, exist_ok=True)
    ov_config = {"CACHE_DIR": cache}
    if threads:
        ov_config["INFERENCE_NUM_THREADS"] = threads
    t = time.time()
    emit("stage", name="load")
    size = job.get("size") or [512, 512]
    sw, sh = int(size[0]), int(size[1])
    if (sw, sh) != (512, 512):
        cache = os.path.join(model, f".ov_cache_{sw}x{sh}")
        os.makedirs(cache, exist_ok=True)
        ov_config["CACHE_DIR"] = cache
        pipe = OVStableDiffusionXLPipeline.from_pretrained(main_dir, ov_config=ov_config, compile=False)
        # Only the picture size changes. optimum's own reshape() doubles the batch for guidance, which SDXL Turbo
        # does not use (guidance 0 = batch 1), so the UNet's picture input is reshaped by hand and the batch stays
        # as the model has it.
        u = pipe.unet.model
        shapes = {}
        for inp in u.inputs:
            ps = inp.get_partial_shape()
            if ps.rank.is_static and ps.rank.get_length() == 4:
                ps = ov.PartialShape([ps[0], ps[1], sh // 8, sw // 8])
            shapes[inp.get_any_name()] = ps
        u.reshape(shapes)
        emit("note", text="unet reshaped", shapes={k: str(v) for k, v in shapes.items()})
        pipe.compile()
    else:
        pipe = OVStableDiffusionXLPipeline.from_pretrained(main_dir, ov_config=ov_config, compile=True)
    dec = None
    if tae_xml:
        core = ov.Core()
        core.set_property({"CACHE_DIR": cache})
        m = core.read_model(tae_xml)
        if (sw, sh) != (512, 512):
            m.reshape({m.inputs[0].get_any_name(): [1, 4, sh // 8, sw // 8]})
        dec = core.compile_model(m, "CPU", {"INFERENCE_NUM_THREADS": threads} if threads else {})
    emit("loaded", sec=round(time.time() - t, 1), tiny_vae=bool(dec), size=[sw, sh], rss_mb=rss_mb())
    i2i = None
    steps = max(1, int(job.get("steps") or 1))
    items = job["items"]
    for i, it in enumerate(items):
        t = time.time()
        w, h = int(it.get("width", 512)), int(it.get("height", 512))
        gen = torch.Generator("cpu").manual_seed(int(it.get("seed", 0)))
        st = max(1, int(it.get("steps") or steps))
        g = float(it.get("guidance") or 0.0)
        kw = dict(prompt=it["prompt"], width=w, height=h, num_inference_steps=st, guidance_scale=g,
                  generator=gen)
        if g > 1.0 and it.get("negative"):
            kw["negative_prompt"] = it["negative"]
        run = pipe
        if it.get("paste"):
            pa = it["paste"]
            if not os.path.exists(pa["bg"]):
                emit("item_skipped", id=it["id"], index=i, reason="no background")
                continue
            from PIL import Image
            col = load_paste().paste_character(Image.open(pa["bg"]), Image.open(pa["char"]).convert("RGBA"),
                                               pa.get("spec"))
            col.save(pa["save"])
            it["init"] = pa["save"]
        if it.get("init"):
            if i2i is None:
                i2i = image_to_image(pipe, main_dir, ov_config)
                emit("i2i_ready", rss_mb=rss_mb())
            from PIL import Image
            strength = float(it.get("strength") or 0.5)
            kw.pop("width"), kw.pop("height")
            kw["image"] = Image.open(it["init"]).convert("RGB").resize((w, h))
            kw["strength"] = strength
            # the model runs int(steps * strength) steps, so ask for enough
            kw["num_inference_steps"] = max(st, int(-(-st // max(strength, 0.05))))
            run = i2i
        if dec is not None:
            lat = run(output_type="latent", **kw).images
            img = to_image(dec(np.asarray(lat, dtype=np.float32))[0])
        else:
            img = run(**kw).images[0]
        os.makedirs(os.path.dirname(it["out"]) or ".", exist_ok=True)
        img.save(it["out"])
        emit("item", id=it["id"], out=it["out"], sec=round(time.time() - t, 2), index=i, total=len(items),
             rss_mb=rss_mb())


def load_paste():
    """dvt/render/paste.py by its path (importing the dvt package would pull in the whole app). The installed
    app has a copy next to this worker; from the source tree it is in app/dvt/render."""
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "paste.py")
    if not os.path.exists(path):
        path = os.path.join(os.path.dirname(here), "dvt", "render", "paste.py")
    spec = importlib.util.spec_from_file_location("dvt_paste", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rss_mb():
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / 1e6)
    except Exception:
        return None


def image_to_image(pipe, main_dir, ov_config):
    """An image-to-image pipeline over the same loaded model parts (no second copy in memory)."""
    from optimum.intel.openvino import modeling_diffusion as md
    cls = getattr(md, "OVStableDiffusionXLImg2ImgPipeline")
    for make in (lambda: cls.from_pipe(pipe) if hasattr(cls, "from_pipe") else None,
                 lambda: cls(**{k: v for k, v in pipe.components.items()}) if hasattr(pipe, "components") else None):
        try:
            p = make()
            if p is not None:
                return p
        except Exception as e:  # noqa: BLE001
            emit("note", msg=f"i2i share failed: {e!r}"[:300])
    return cls.from_pretrained(main_dir, ov_config=ov_config, compile=True)


if __name__ == "__main__":
    main(run)
