"""ffmpeg helpers: frames are piped straight into the encoder (no temp images)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from ..paths import install_dir

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
BELOW_NORMAL = 0x00004000 if os.name == "nt" else 0


def ffmpeg_bin(name: str = "ffmpeg") -> str:
    exe = name + (".exe" if os.name == "nt" else "")
    for cand in (os.path.join(install_dir(), "ffmpeg", exe), os.path.join(install_dir(), exe)):
        if os.path.exists(cand):
            return cand
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"{name} not found")


def popen_kwargs() -> dict:
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = NO_WINDOW | BELOW_NORMAL
    return kw


def run(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **popen_kwargs())
    if check and p.returncode != 0:
        raise RuntimeError(f"{os.path.basename(args[0])} failed: {p.stderr.decode('utf-8', 'replace')[-1500:]}")
    return p


def rate_cap(W: int, H: int, fps: float) -> list[str]:
    """Trần bitrate theo mức YouTube khuyên (khoảng 11 Mbps cho 1080p 30 hình/giây, 5 Mbps cho 720p): hạt phim
    và nền gỗ làm CRF đơn thuần đẻ ra file rất nặng mà mắt không thấy khác."""
    kbps = max(1500, int(W * H * float(fps) * 0.18 / 1000))
    return ["-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k"]


class FrameWriter:
    """Pipe raw RGB frames into libx264."""

    def __init__(self, path: str, W: int, H: int, fps: int, crf: int = 20, preset: str = "veryfast",
                 threads: int = 0):
        self.path = path
        self.W, self.H = W, H
        self.count = 0
        args = [ffmpeg_bin(), "-y", "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                "-an", "-c:v", "libx264", "-preset", preset, "-crf", str(crf), *rate_cap(W, H, fps),
                "-pix_fmt", "yuv420p", "-r", str(fps)]
        if threads:
            args += ["-threads", str(threads)]
        args += [path]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **popen_kwargs())

    def write(self, frame) -> None:
        assert frame.shape[0] == self.H and frame.shape[1] == self.W
        try:
            self.proc.stdin.write(frame.tobytes())
        except (BrokenPipeError, OSError):
            err = self.proc.stderr.read().decode("utf-8", "replace")
            raise RuntimeError("ffmpeg stopped: " + err[-1500:])
        self.count += 1

    def close(self) -> None:
        self.proc.stdin.close()
        err = self.proc.stderr.read().decode("utf-8", "replace")
        rc = self.proc.wait()
        if rc != 0:
            raise RuntimeError("ffmpeg failed: " + err[-1500:])

    def abort(self) -> None:
        try:
            self.proc.kill()
        except Exception:
            pass


def concat_and_mux(segments: list[str], audio_wav: str, out_path: str, loudnorm: bool = True,
                   lufs: float = -14.0) -> None:
    """Join video segments without re-encoding and add the final audio track."""
    lst = out_path + ".txt"
    with open(lst, "w", encoding="utf-8") as f:
        for s in segments:
            f.write("file '" + os.path.abspath(s).replace("\\", "/").replace("'", "'\\''") + "'\n")
    af = [f"loudnorm=I={lufs}:TP=-1.5:LRA=11"] if loudnorm else []
    args = [ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
            "-i", audio_wav, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy"]
    if af:
        args += ["-af", ",".join(af)]
    args += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", out_path]
    try:
        run(args)
    finally:
        try:
            os.remove(lst)
        except OSError:
            pass


def make_proxy(src: str, dst: str, height: int = 480, fps: int = 10) -> None:
    """Small copy used for Gemini review (fewer tokens)."""
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", src, "-vf", f"scale=-2:{height},fps={fps}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "64k", dst])


def probe_duration(path: str) -> float:
    p = run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path])
    return float(p.stdout.decode().strip() or 0)


def grab_frame(src: str, t: float, dst: str) -> None:
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", dst])


def has_audio(path: str) -> bool:
    p = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       **popen_kwargs())
    return "Audio:" in p.stderr.decode("utf-8", "replace")


def add_bookends(main: str, intro: str, outro: str, out_path: str, W: int, H: int, fps: int, crf: int = 20,
                 lufs: float = -14.0) -> float:
    """Gắn đoạn mở đầu và đoạn kết của kênh vào trước và sau video. Mỗi đoạn được đưa về đúng cỡ khung (thêm viền
    nếu khác tỷ lệ), đúng số khung/giây, âm thanh chuẩn độ to. Trả về độ dài đoạn mở đầu (để dời phụ đề, mục lục)."""
    clips = [c for c in (intro, main, outro) if c]
    args = [ffmpeg_bin(), "-y", "-loglevel", "error"]
    for c in clips:
        args += ["-i", c]
    fl, cat = [], ""
    for i, c in enumerate(clips):
        fl.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,"
                  f"setsar=1,fps={fps},format=yuv420p[v{i}]")
        if has_audio(c):
            norm = "" if c == main else f",loudnorm=I={lufs}:TP=-1.5:LRA=11"
            fl.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo{norm}[a{i}]")
        else:
            d = probe_duration(c)
            fl.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{d:.3f}[a{i}]")
        cat += f"[v{i}][a{i}]"
    fl.append(f"{cat}concat=n={len(clips)}:v=1:a=1[v][a]")
    args += ["-filter_complex", ";".join(fl), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", str(crf), *rate_cap(W, H, fps), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", out_path]
    run(args)
    return probe_duration(intro) if intro else 0.0


def fix_loudness(path: str, target: float = -14.0, tol: float = 0.7) -> float | None:
    """Đo độ to cả bài (LUFS); lệch quá tol thì chỉnh âm lượng (giữ nguyên hình, chặn đỉnh) cho đúng chuẩn.
    Trả về độ to sau cùng."""
    from ..audio.mix import loudness
    cur = loudness(path)
    if cur is None or abs(cur - target) <= tol:
        return cur
    tmp = path + ".loud.mp4"
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", path, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
         "-af", f"volume={target - cur:.2f}dB,alimiter=limit=0.89:level=disabled", "-c:a", "aac", "-b:a", "192k",
         "-ar", "48000", "-movflags", "+faststart", tmp])
    os.replace(tmp, path)
    return loudness(path)
