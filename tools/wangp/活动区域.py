# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "opencv-python-headless"]
# ///
"""从生成视频的局部运动估计活动区，保留其余原画。"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    capture = cv2.VideoCapture(str(args.video))
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    size = (max(1, width // 4), max(1, height // 4))
    motion = np.zeros((size[1], size[0]), dtype=np.float32)
    persistent = np.zeros_like(motion, dtype=np.uint16)
    previous = None
    first = None
    count = 0
    while True:
        available, frame = capture.read()
        if not available:
            break
        count += 1
        if count < 9 or (count - 1) % 4:
            continue
        gray = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), size, interpolation=cv2.INTER_AREA)
        if previous is not None:
            flow = cv2.calcOpticalFlowFarneback(previous, gray, None, .5, 3, 15, 3, 5, 1.2, 0)
            magnitude = np.linalg.norm(flow - np.median(flow, axis=(0, 1)), axis=2)
            motion = np.maximum(motion, magnitude)
            persistent += magnitude > .7
        else:
            first = gray
        previous = gray
    capture.release()
    if first is None:
        raise ValueError("无法读取用于识别活动区域的视频")
    # A distant comparison catches a slow displacement between sampled frames.
    total_flow = cv2.calcOpticalFlowFarneback(first, previous, None, .5, 3, 15, 3, 5, 1.2, 0)
    displacement = np.linalg.norm(total_flow - np.median(total_flow, axis=(0, 1)), axis=2)
    active = np.uint8((persistent >= 2) | (motion > 2.0) | (displacement > 2.2)) * 255
    active = cv2.morphologyEx(active, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    active = cv2.dilate(active, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(active, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    polygons = []
    covered = 0
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 30:
            continue
        covered += area
        points = cv2.approxPolyDP(contour, 1.4, True).reshape(-1, 2)
        if len(points) >= 3:
            polygons.append([[int(x * width / size[0]), int(y * height / size[1])] for x, y in points])
    fraction = covered / (size[0] * size[1])
    flags = []
    if not polygons:
        flags.append("未检出明显运动，需核对剧本动作")
        # Leave the first frame as the backing except for a negligible blend seam.
        polygons = [[[0, 0], [1, 0], [0, 1]]]
    if fraction > .40:
        flags.append("活动区超过画面四成，需核对静止背景和道具是否被重画")
    data = {
        "活动区域": polygons,
        "羽化像素": 4,
        "色彩": {"饱和度": .86, "对比度": .94, "亮度": .018},
        "活动区占比": round(fraction, 4),
        "待目检": flags,
    }
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
