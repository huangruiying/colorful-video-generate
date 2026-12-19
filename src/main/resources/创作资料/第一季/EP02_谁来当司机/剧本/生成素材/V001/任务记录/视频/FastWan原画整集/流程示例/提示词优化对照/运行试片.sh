#!/bin/zsh
set -eu
batch='src/main/resources/创作资料/第一季/EP02_谁来当司机/剧本/生成素材/V001'
records="$batch/任务记录/视频"
out="$records/FastWan原画整集/流程示例/提示词优化对照"
preset='tools/wangp/FastWan-原画.json'
address='http://192.168.5.26:7860'
parent=$(ps -axo pid,ppid,command | awk '/Python .*tools\/wangp\/整集生成.py.*--original/ && !/awk|caffeinate|运行试片/ {print $1; exit}')
if [ -n "$parent" ]; then
  kill -STOP "$parent"
  trap 'kill -CONT "$parent" 2>/dev/null || true' EXIT
  existing=$(pgrep -P "$parent" -f 'node .*wangp试点' || true)
  if [ -n "$existing" ]; then
    while state=$(ps -p "$existing" -o stat=) && [ -n "$state" ] && [[ "$state" != Z* ]]; do sleep 3; done
  fi
fi
base="$records/EP02_S01_001_A/按验收流程重制/媒体.mp4"
a="$out/002A"
b="$out/002B"
c="$out/003A"
run_shot() {
  local input="$1" prompt="$2" target="$3"
  if [ ! -s "$target/媒体检查.json" ]; then
    node tools/wangp试点.cjs "$address" "$input" "$prompt" "$target" "$preset"
  fi
}
combine() {
  python3 -B - "$@" <<'PY'
from pathlib import Path
import runpy,sys
m=runpy.run_path('tools/wangp/整集生成.py')
out=Path(sys.argv[1]).resolve()
sources=[Path(p).resolve() for p in sys.argv[2:]]
if not out.exists():
 m['compose'](sources,out,832,480,121*len(sources))
print(out,flush=True)
PY
}
src_a="$batch/图片/EP02_S01_002_A/首帧_01.png"
run_shot "$src_a" "$out/002A_提交提示词.txt" "$a"
cp -n "$records/EP02_S01_002_A/WanGP原画动作修订/活动区域.json" "$a/活动区域.json"
if [ ! -s "$a/采用.mp4" ]; then
  uv run --no-project tools/原画局部合成.py "$src_a" "$a/媒体.mp4" "$a/活动区域.json" "$a/采用.mp4"
  ffmpeg -v error -n -sseof -0.3 -i "$a/采用.mp4" -update 1 "$a/采用尾帧.png"
fi
combine "$out/10秒_新版提示词试片.mp4" "$base" "$a/采用.mp4"
run_shot "$a/采用尾帧.png" "$out/002B_提交提示词.txt" "$b"
cp -n "$records/EP02_S01_002_B/WanGP原画动作修订/活动区域.json" "$b/活动区域.json"
if [ ! -s "$b/采用.mp4" ]; then
  uv run --no-project tools/原画局部合成.py "$a/采用尾帧.png" "$b/媒体.mp4" "$b/活动区域.json" "$b/采用.mp4"
fi
src_c="$batch/图片/EP02_S01_003_A/首帧_02.png"
run_shot "$src_c" "$out/003A_提交提示词.txt" "$c"
if [ ! -s "$c/采用.mp4" ]; then
  uv run --no-project tools/wangp/活动区域.py "$c/媒体.mp4" "$c/活动区域.json"
  uv run --no-project tools/原画局部合成.py "$src_c" "$c/媒体.mp4" "$c/活动区域.json" "$c/采用.mp4"
fi
combine "$out/20秒_新版提示词试片.mp4" "$base" "$a/采用.mp4" "$b/采用.mp4" "$c/采用.mp4"
