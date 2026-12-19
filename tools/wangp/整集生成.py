"""按批次清单串行生成 WanGP 视频，并在全部媒体验证通过后自动拼接。"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "tools/wangp试点.cjs"
STYLE = "保留首帧细深棕描边、暖色低饱和配色、角色五官和服装。只做本段明确的动作，保持背景、光线和道具状态。无字幕，不自行加人物和切镜。"


def load(file):
    return json.loads(file.read_text(encoding="utf-8"))


def save(file, data):
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(file)


def local_file(value):
    file = (ROOT / value).resolve()
    if not file.is_relative_to(ROOT) or not file.is_file():
        raise ValueError(f"有效的项目文件不存在：{value}")
    return file


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def check_media(file, width, height, frames):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,avg_frame_rate,nb_frames", "-of", "json", str(file)],
        check=True, capture_output=True, text=True,
    )
    stream = json.loads(result.stdout)["streams"][0]
    if (stream["width"], stream["height"], stream["avg_frame_rate"], int(stream["nb_frames"])) != (
        width, height, "24/1", frames,
    ):
        raise ValueError(f"视频尺寸、帧率或帧数不符：{file}，实测 {stream}")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(file), "-map", "0:v:0", "-f", "null", "-"],
        check=True,
    )


def extract_tail(media, tail):
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-sseof", "-0.3", "-i", str(media),
         "-map", "0:v:0", "-update", "1", str(tail)],
        check=True,
    )


def recover_download(address, url, file):
    expected, actual = urlsplit(address), urlsplit(url)
    if (expected.scheme, expected.netloc) != (actual.scheme, actual.netloc):
        raise ValueError("恢复媒体地址与当前 WanGP 实例不一致")
    temporary = file.with_suffix(".part")
    opener = build_opener(ProxyHandler({}))
    with opener.open(url, timeout=120) as response, temporary.open("wb") as output:
        start = response.read(12)
        if start[4:8] != b"ftyp":
            raise ValueError("恢复下载未返回 MP4")
        output.write(start)
        while data := response.read(1024 * 1024):
            output.write(data)
    temporary.replace(file)


class PendingSegment(RuntimeError):
    """已有提交记录，须先核对结果。"""


def make_segment(address, image, prompt, preset, task_dir):
    task_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = task_dir / "采用提示词.txt"
    if prompt_file.exists() and prompt_file.read_text(encoding="utf-8") != prompt:
        raise ValueError(f"本次提示词与已记录提示词不一致：{task_dir}")
    prompt_file.write_text(prompt, encoding="utf-8")
    attempts = sorted(task_dir.glob("尝试-[0-9][0-9]"))
    current = attempts[-1] if attempts else None

    if current:
        request_file = current / "请求.json"
        if not request_file.is_file():
            raise PendingSegment(f"尝试状态缺失，需先核对队列：{current}")
        request = load(request_file)
        if not (current / "媒体.mp4").exists() and request.get("url"):
            recover_download(address, request["url"], current / "媒体.mp4")
        if (current / "媒体.mp4").exists():
            if not (current / "媒体检查.json").exists():
                subprocess.run(["node", str(PILOT), "--verify", str(current)], check=True)
            return current
        if request["state"] not in ("准备", "提交前失败"):
            raise PendingSegment(f"任务可能已受理，先核对队列，避免重复提交：{current}")

    attempt = task_dir / f"尝试-{len(attempts) + 1:02}"
    subprocess.run(
        ["node", str(PILOT), address, str(image), str(prompt_file), str(attempt), str(preset)],
        check=True,
    )
    return attempt


def compose(media, output, width, height, frames):
    # Concat demuxing needs a shared track time base and encoder settings.
    temp = output.with_name("待验收.mp4")
    with TemporaryDirectory(dir=output.parent) as work:
        work = Path(work)
        for index, source in enumerate(media):
            normalized = work / f"{index:04}.mp4"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-i", str(source), "-map", "0:v:0", "-an",
                 "-r", "24", "-c:v", "libx264", "-threads", "2", "-preset", "fast",
                 "-crf", "16", "-pix_fmt", "yuv420p", "-video_track_timescale", "24000",
                 str(normalized)],
                check=True,
            )
        listing = work / "segments.ffconcat"
        listing.write_text("ffconcat version 1.0\n" + "".join(
            f"file '{index:04}.mp4'\n" for index in range(len(media))
        ), encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", str(listing),
             "-map", "0:v:0", "-c", "copy", "-movflags", "+faststart", str(temp)],
            check=True,
        )
    check_media(temp, width, height, frames)
    temp.replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address")
    parser.add_argument("manifest")
    parser.add_argument("--reuse", required=True, help="已验收视频的段号与项目相对路径 JSON")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--original", action="store_true", help="保存原画并合成活动区域")
    args = parser.parse_args()
    os.chdir(ROOT)
    manifest = local_file(args.manifest)
    batch = manifest.parent
    preset = Path(__file__).with_name("FastWan-原画.json")
    settings = load(preset)
    width, height = map(int, settings["resolutionBudget"].split("x"))
    reuse_file = local_file(args.reuse)
    reuse = load(reuse_file)
    source = load(manifest)
    if digest(local_file(source["剧本文件"])) != source["剧本SHA256"]:
        raise ValueError("正式剧本与批次清单的哈希不一致")
    segments = []
    seen = set()
    for entry in source["生成段"]:
        name = entry["编号"]
        if not re.fullmatch(r"[A-Z0-9_]+", name) or name in seen:
            raise ValueError(f"无效或重复的生成段编号：{name}")
        definition = local_file(entry["文件"])
        segment = load(definition)
        previous = segment.get("上一生成段编号")
        if segment["承接方式"] == "同镜续段" and previous not in seen:
            raise ValueError(f"{name} 缺少在前面的续接段")
        prompt = definition.with_name("视频提示词.txt").read_text(encoding="utf-8").strip()
        if not prompt:
            raise ValueError(f"{name} 视频提示词为空")
        image = local_file(segment["首帧"]["图片"])
        segments.append((name, segment, image, prompt))
        seen.add(name)
    if set(reuse) - seen:
        raise ValueError("复用清单中存在非本批次段号")
    for file in reuse.values():
        check_media(local_file(file), width, height, settings["frames"])
    print(f"{source['集号']} 共 {len(segments)} 段，已验收复用 {len(reuse)} 段", flush=True)
    if args.check:
        return

    name_scope = "FastWan原画整集" if args.original else "FastWan整集"
    task_root = batch / "任务记录/视频" / name_scope
    produced = batch / "成片" / name_scope
    task_root.mkdir(parents=True, exist_ok=True)
    produced.mkdir(parents=True, exist_ok=True)
    batch_lock = (task_root / "执行锁").open("a")
    try:
        fcntl.flock(batch_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise RuntimeError("本批次已有程序在运行") from error
    status_path = task_root / "进度.json"
    identity = {"批次SHA256": digest(manifest), "参数SHA256": digest(preset), "复用SHA256": digest(reuse_file)}
    if status_path.exists() and load(status_path).get("计划") != identity:
        raise ValueError("批次、参数或复用清单已变更，须单独核对已有结果")
    results = {}
    tails = {}
    pending = {}
    consecutive_failures = 0
    status = {"集号": source["集号"], "总数": len(segments), "计划": identity, "状态": "生成中", "完成": results, "待补": pending}
    save(status_path, status)

    try:
        for index, (name, segment, image, prompt) in enumerate(segments, 1):
            status["当前"] = name
            save(status_path, status)
            try:
                if name in reuse:
                    media = local_file(reuse[name])
                    checks = []
                else:
                    if segment["承接方式"] == "同镜续段":
                        previous = segment["上一生成段编号"]
                        if previous not in tails:
                            raise PendingSegment(f"等待上一段实际尾帧：{previous}")
                        image = tails[previous]
                    print(f"[{index}/{len(segments)}] 生成 {name}", flush=True)
                    attempt = make_segment(args.address, image, STYLE + "\n" + prompt, preset, task_root / name)
                    media = attempt / "媒体.mp4"
                    report = load(attempt / "媒体检查.json")
                    applied = report.get("applied") or {}
                    if (applied.get("model_type"), applied.get("video_length"), applied.get("seed"),
                        applied.get("num_inference_steps"), applied.get("resolution")) != (
                        "ti2v_2_2_fastwan", settings["frames"], settings["seed"],
                        settings["steps"], settings["resolutionBudget"],
                    ):
                        raise ValueError(f"{name} 媒体内嵌参数与本批配置不一致")
                    checks = report["flags"]
                    if any("black_duration:" in flag for flag in checks):
                        raise ValueError(f"{name} 检出黑帧，暂停自动合成，保留原始输出")
                    if args.original:
                        mask = attempt / "活动区域.json"
                        composite = attempt / "原画局部合成.mp4"
                        if not mask.is_file():
                            subprocess.run(
                                ["uv", "run", "--no-project", str(Path(__file__).with_name("活动区域.py")),
                                 str(media), str(mask)], check=True,
                            )
                        if not composite.is_file():
                            temporary = attempt / "原画局部合成-在制.mp4"
                            if temporary.exists():
                                temporary.unlink()
                            subprocess.run(
                                ["uv", "run", "--no-project", str(ROOT / "tools/原画局部合成.py"),
                                 str(image), str(media), str(mask), str(temporary)], check=True,
                            )
                            check_media(temporary, width, height, settings["frames"])
                            temporary.replace(composite)
                        media = composite
                        checks += load(mask).get("待目检", [])
                check_media(media, width, height, settings["frames"])
                tail = task_root / name / "实际尾帧.png"
                tail.parent.mkdir(parents=True, exist_ok=True)
                extract_tail(media, tail)
                tails[name] = tail
                results[name] = {"视频": str(media.relative_to(ROOT)), "复用": name in reuse, "待目检信号": checks}
                save(status_path, status)
                consecutive_failures = 0
            except PendingSegment as error:
                pending[name] = str(error)
                save(status_path, status)
                print(f"[{index}/{len(segments)}] 待补 {name}：{error}", flush=True)
            except (subprocess.CalledProcessError, ValueError, OSError) as error:
                pending[name] = str(error)
                consecutive_failures += 1
                save(status_path, status)
                print(f"[{index}/{len(segments)}] 失败 {name}：{error}", flush=True)
                if consecutive_failures >= 3:
                    raise RuntimeError("连续三段处理失败，需检查服务与下载通道") from error
        if pending:
            status["状态"] = "独立段已处理，等待补齐缺段"
            status.pop("当前", None)
            save(status_path, status)
            return
        status["状态"] = "合成中"
        save(status_path, status)
        output = produced / f"{source['集号']}_无配音整集.mp4"
        compose([local_file(entry["视频"]) for entry in results.values()], output, width, height,
                len(results) * settings["frames"])
        status.update({"状态": "已合成，待整集画面验收", "成片": str(output.relative_to(ROOT))})
        status.pop("当前", None)
        save(status_path, status)
        print(output, flush=True)
    except Exception as error:
        status.update({"状态": "中断", "错误": str(error)})
        save(status_path, status)
        raise


if __name__ == "__main__":
    main()
