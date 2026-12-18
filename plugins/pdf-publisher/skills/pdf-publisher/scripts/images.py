"""
Image facts from file headers (PNG, JPEG), standard library only, and optional downsampling
with macOS `sips`.

  info(path)                     -> {"format", "width", "height", "space"}  (space: RGB, CMYK, Gray)
  ppi(info, placed_w_pt, placed_h_pt) -> effective resolution at the placed size (the lower axis)
  downsample(path, out_dir, max_w_px) -> new path, or None when sips is not available
"""
import shutil
import struct
import subprocess
from pathlib import Path


def info(path):
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
        space = {0: "Gray", 2: "RGB", 3: "RGB", 4: "Gray", 6: "RGB"}.get(ctype, "?")
        return {"format": "png", "width": w, "height": h, "space": space}
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 4 <= len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w, comps = struct.unpack(">HHB", data[i + 5:i + 10])
                space = {1: "Gray", 3: "RGB", 4: "CMYK"}.get(comps, "?")
                return {"format": "jpg", "width": w, "height": h, "space": space}
            i += 2 + seg
        raise ValueError(f"{path}: JPEG without a frame header")
    raise ValueError(f"{path}: only PNG and JPEG images are supported")


def ppi(im, placed_w_pt, placed_h_pt=None):
    """Effective pixels per inch at the placed size. With both sizes (an image cropped to fill
    a box), the axis that is stretched more decides."""
    vals = [im["width"] / (placed_w_pt / 72)]
    if placed_h_pt:
        vals.append(im["height"] / (placed_h_pt / 72))
    return min(vals)


def has_sips():
    return shutil.which("sips") is not None


def downsample(path, out_dir, max_w_px, to_srgb=False):
    """Scale an image down to max_w_px wide (and convert CMYK to sRGB if asked) with sips.
    Returns the new path, or None when sips is missing or fails."""
    if not has_sips():
        return None
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    src = Path(path)
    dst = out_dir / src.name
    cmd = ["sips", "--resampleWidth", str(int(max_w_px)), str(src), "--out", str(dst)]
    if to_srgb:
        prof = "/System/Library/ColorSync/Profiles/sRGB Profile.icc"
        if Path(prof).exists():
            cmd[1:1] = ["--matchTo", prof]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return dst if r.returncode == 0 and dst.exists() else None
