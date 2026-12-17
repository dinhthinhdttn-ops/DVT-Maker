"""Download a model from the Hugging Face Hub, with byte progress.

job = {"sources": [[repo, allow_patterns|null], ...], "dest": folder|null}
dest = null keeps files in the HF cache (HF_HOME), where some engines look for them.
Progress is measured by watching the bytes on disk, which works with every download backend.
"""
import fnmatch
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, main  # noqa: E402


def folder_bytes(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                fp = os.path.join(root, f)
                if not os.path.islink(fp):
                    total += os.path.getsize(fp)
            except OSError:
                pass
    return total


def repo_size(api, repo: str, allow) -> int:
    try:
        info = api.model_info(repo, files_metadata=True)
    except Exception:
        return 0
    total = 0
    for s in info.siblings or []:
        if allow and not any(fnmatch.fnmatch(s.rfilename, p) for p in allow):
            continue
        total += s.size or 0
    return total


def run(job: dict) -> None:
    from huggingface_hub import HfApi, snapshot_download, constants
    api = HfApi()
    sources = job["sources"]
    dest = job.get("dest")
    sizes = [repo_size(api, r, a) for r, a in sources]
    total = sum(sizes)
    emit("size", total=total)

    def watch_dirs():
        if dest:
            return [dest]
        hub = constants.HF_HUB_CACHE
        return [os.path.join(hub, "models--" + r.replace("/", "--")) for r, _ in sources]

    base = sum(folder_bytes(d) for d in watch_dirs() if os.path.isdir(d))
    stop = threading.Event()

    def ticker():
        last = -1
        while not stop.wait(1.0):
            now = sum(folder_bytes(d) for d in watch_dirs() if os.path.isdir(d)) - base
            if now != last:
                last = now
                emit("download", done=max(0, now), total=total)

    th = threading.Thread(target=ticker, daemon=True)
    th.start()
    try:
        outs = []
        for (repo, allow) in sources:
            tries = 0
            while True:
                try:
                    kw = {"allow_patterns": allow}
                    if dest:
                        kw["local_dir"] = dest if len(sources) == 1 else os.path.join(dest, repo.split("/")[-1])
                    outs.append(snapshot_download(repo, **kw))
                    break
                except Exception as e:  # network hiccup: resume where it stopped
                    tries += 1
                    if tries >= 5:
                        raise
                    emit("retry", repo=repo, n=tries, msg=repr(e)[:300])
                    time.sleep(min(60, 5 * 2 ** (tries - 1)))
            emit("item", id=repo, out=outs[-1])
    finally:
        stop.set()
        th.join(2)
    emit("download", done=total, total=total)


if __name__ == "__main__":
    main(run)
