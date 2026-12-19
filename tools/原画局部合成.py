# /// script
# requires-python = ">=3.10"
# dependencies = ["Pillow"]
# ///
"""将生成片段的活动区域合成到固定机位的原画。"""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFilter


def media_format(file: Path) -> tuple[int, int, str]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,avg_frame_rate", "-of", "json", str(file)],
        check=True, capture_output=True, text=True,
    )
    stream = json.loads(result.stdout)["streams"][0]
    return stream["width"], stream["height"], stream["avg_frame_rate"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("generated", type=Path)
    parser.add_argument("mask_spec", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    with Image.open(args.original) as original:
        size = original.size
    width, height, fps = media_format(args.generated)
    if (width, height) != size:
        raise SystemExit("原画与生成视频的尺寸必须一致")
    spec = json.loads(args.mask_spec.read_text(encoding="utf-8"))
    mask = Image.new("L", size)
    draw = ImageDraw.Draw(mask)
    for polygon in spec["活动区域"]:
        draw.polygon([tuple(point) for point in polygon], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(spec.get("羽化像素", 8)))
    protected = ImageDraw.Draw(mask)
    for polygon in spec.get("保留原画区域", []):
        protected.polygon([tuple(point) for point in polygon], fill=0)
    if mask.getbbox() is None:
        raise SystemExit("遮罩没有活动区域")

    color = spec.get("色彩", {})
    saturation = float(color.get("饱和度", 1))
    contrast = float(color.get("对比度", 1))
    brightness = float(color.get("亮度", 0))
    filters = (
        f"[1:v]eq=saturation={saturation}:contrast={contrast}:brightness={brightness},format=rgba[video];"
        "[2:v]format=gray[mask];[video][mask]alphamerge=shortest=1[region];"
        "[0:v][region]overlay=shortest=1:format=auto[out]"
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        mask_path = Path(tmp) / "mask.png"
        mask.save(mask_path)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-n", "-loop", "1", "-framerate", fps,
             "-i", str(args.original), "-i", str(args.generated), "-loop", "1",
             "-framerate", fps, "-i", str(mask_path), "-filter_complex", filters,
             "-map", "[out]", "-an", "-c:v", "libx264", "-crf", "15", "-pix_fmt",
             "yuv420p", "-movflags", "+faststart", str(args.output)],
            check=True,
        )


if __name__ == "__main__":
    main()
