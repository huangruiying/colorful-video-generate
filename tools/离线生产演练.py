#!/usr/bin/env python3
"""整集自动化生产的离线演练：配音 → 排时 → 视频 → 合成。

全部输出写到项目外的工作目录，不改项目内任何文件，不发网络请求。
模拟后端与 ZEALMAN 接口同形（提交→prompt_id→查询→url→下载），
配音用 macOS `say` 代替声音克隆，视频用首帧推镜代替图生视频，
目的是验证调度顺序、依赖、断点续跑和成片拼接，而不是画面效果。
"""
import argparse
import base64
import hashlib
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FPS, FRAMES, W, H = 24, 121, 832, 480          # 与已验证的 Wan2.2 输出一致
CLIP_MS = round(FRAMES / FPS * 1000)            # 5042
LEAD_MS, GAP_MS, TAIL_MS = 300, 250, 300        # 段首留白、句间停顿、段尾留白
VOICE_RATE = {'满满': 210, '豆豆': 215, '米粒': 220, '小北': 200,
              '妈妈': 190, '爸爸': 175, '奶奶': 165, '爷爷': 160}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, data):
    tmp = Path(path).with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def sh(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def probe_ms(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'csv=p=0', str(path)], check=True, capture_output=True, text=True)
    return round(float(out.stdout) * 1000)


def data_url(path, mime):
    return f'data:{mime};base64,' + base64.b64encode(Path(path).read_bytes()).decode()


# ---------------------------------------------------------------- 后端

class MockZealman:
    """模拟 /api/workflow/generate 与 /api/workflow/result；第一次查询返回 pending。"""

    def __init__(self, path):
        self.path = path
        self.jobs = read(path) if path.exists() else {}

    def generate(self, request):
        wf, inputs = request['workflow_id'], request['input_values']
        if wf.startswith('API-N2'):
            assert inputs['ref_audio_0'].startswith('data:audio/flac;base64,') and inputs['prompt_2'].strip()
            kind = 'audio'
        else:
            assert inputs['ref_image_0'].startswith('data:image/png;base64,') and inputs['prompt'].strip()
            assert inputs['value'] == W and inputs['Number'] == '5'
            kind = 'video'
        pid = f'mock-{len(self.jobs) + 1:06}'
        # 模拟服务端只留下渲染所需的最小信息（真实服务端会自己保存输入）
        self.jobs[pid] = {'kind': kind, 'polls': 0, 'meta': request.get('_mock', {})}
        save(self.path, self.jobs)
        return {'success': True, 'prompt_id': pid}

    def result(self, pid):
        job = self.jobs[pid]
        job['polls'] += 1
        save(self.path, self.jobs)
        if job['polls'] == 1:
            return {'success': True, 'pending': True}
        return {'success': True, 'pending': False,
                'results': [{'type': job['kind'], 'url': f'/output/{pid}'}]}

    def download(self, url, dest):
        job = self.jobs[url.rsplit('/', 1)[1]]
        meta = job['meta']
        with tempfile.TemporaryDirectory() as tmp:
            if job['kind'] == 'audio':
                aiff = Path(tmp) / 'a.aiff'
                sh('say', '-v', 'Tingting', '-r', str(VOICE_RATE.get(meta['说话人'], 190)),
                   '-o', str(aiff), meta['台词'])
                sh('ffmpeg', '-y', '-v', 'error', '-i', str(aiff), '-ar', '48000', '-ac', '1', str(dest))
            else:
                vf = (f'scale={W*2}:{H*2}:force_original_aspect_ratio=decrease,'
                      f'pad={W*2}:{H*2}:(ow-iw)/2:(oh-ih)/2,'
                      f"zoompan=z='min(zoom+0.0006,1.07)':d={FRAMES}:s={W}x{H}:fps={FPS}"
                      f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'")
                sh('ffmpeg', '-y', '-v', 'error', '-i', meta['首帧'], '-vf', vf, '-frames:v', str(FRAMES),
                   '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', str(dest))


# ---------------------------------------------------------------- 通用任务执行（提交一次 → 记编号 → 查询 → 下载）

class Runner:
    def __init__(self, work, backend, stop_after):
        self.work, self.backend = work, backend
        self.journal = work / '状态.json'
        self.state = read(self.journal) if self.journal.exists() else {}
        self.submits, self.stop_after = 0, stop_after

    def flush(self):
        save(self.journal, self.state)

    def task(self, stage, ident):
        return self.state.setdefault(stage, {}).get(ident)

    def run(self, stage, ident, request, dest):
        """返回 True=已有可用文件；False=本次未完成（受理未知/等待）。"""
        jobs = self.state.setdefault(stage, {})
        job = jobs.get(ident)
        if job and job['状态'] == '完成' and Path(job['文件']).exists():
            return True
        if job and job['状态'] == '受理未知':
            return False                                   # 真实环境：先查面板，绝不自动重提
        if not job:
            if self.stop_after is not None and self.submits >= self.stop_after:
                raise SystemExit(f'[演练中断] 已提交 {self.submits} 个任务后模拟进程退出')
            job = jobs[ident] = {'状态': '受理未知', 'prompt_id': None, '文件': None}
            self.flush()                                   # 先落盘，再发请求
            resp = self.backend.generate(request)
            if not (resp.get('success') and resp.get('prompt_id')):
                return False
            job.update(状态='已受理', prompt_id=resp['prompt_id'])
            self.flush()
            self.submits += 1
        for _ in range(180):
            resp = self.backend.result(job['prompt_id'])
            if resp.get('pending'):
                continue                                   # 真实环境此处 sleep 10 秒
            hit = next((r for r in resp.get('results', []) if r.get('url')), None)
            if not hit:
                job['状态'] = '结束无有效输出'
                self.flush()
                return False
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix('.part' + dest.suffix)
            self.backend.download(hit['url'], part)
            job['时长毫秒'] = probe_ms(part)                 # 下载后本机实测，不信服务端 metadata
            part.replace(dest)
            job.update(状态='完成', 文件=str(dest))
            self.flush()
            return True
        job['状态'] = '等待超时'
        self.flush()
        return False


# ---------------------------------------------------------------- 四个阶段

def stage_audio(ctx):
    for line_id in ctx['用到的台词']:
        line = ctx['台词'][line_id]
        if line['说话人依据'] != '原文明确' and not ctx['演练']:
            ctx['阻塞'][line_id] = '说话人待确认'
            continue
        req = {'workflow_id': 'API-N2-单人声音克隆FishAudioS2pro',
               'input_values': {'ref_audio_0': data_url(ROOT / line['参考音频'], 'audio/flac'),
                                'prompt_2': line['台词原文']},
               '_mock': {'说话人': line['说话人'], '台词': line['台词原文']}}
        ctx['runner'].run('配音', line_id, req, ctx['work'] / '音频' / f'{line_id}.wav')


def stage_timing(ctx):
    plan = {}
    for seg in ctx['段']:
        sid, refs = seg['生成段编号'], seg['台词引用']
        cursor, placed, why = LEAD_MS, [], None
        for ref in refs:
            job = ctx['runner'].task('配音', ref['台词编号'])
            if not job or job['状态'] != '完成':
                why = f"缺配音 {ref['台词编号']}"
                break
            start = math.ceil(cursor / 100) * 100
            placed.append({'台词编号': ref['台词编号'], '开始毫秒': start,
                           '音频起点毫秒': 0, '音频终点毫秒': job['时长毫秒']})
            cursor = start + job['时长毫秒'] + GAP_MS
        need = (cursor - GAP_MS + TAIL_MS) if placed else 0
        if why is None and need > seg['目标时长毫秒']:
            why = f'对白需 {need} 毫秒，超过 {seg["目标时长毫秒"]} 毫秒容器，需重新编排'
        plan[sid] = {'台词引用': placed, '所需毫秒': need, '问题': why}
    save(ctx['work'] / '排时建议.json', plan)
    ctx['排时'] = plan


def stage_video(ctx):
    for seg in ctx['段']:
        sid = seg['生成段编号']
        timing = ctx['排时'][sid]
        if timing['问题'] and not (ctx['演练'] and timing['问题'].startswith('对白需')):
            ctx['阻塞'][sid] = timing['问题']
            continue
        if seg['检查状态']['图片'] != '通过' and not ctx['演练']:
            ctx['阻塞'][sid] = '首帧未通过视觉检查'
            continue
        first = ROOT / seg['首帧']['图片']
        if seg['承接方式'] == '同镜续段':                     # 续段首帧 = 前段实际尾帧
            prev = ctx['runner'].task('视频', seg['上一生成段编号'])
            if not prev or prev['状态'] != '完成':
                ctx['阻塞'][sid] = f"等待 {seg['上一生成段编号']} 的实际尾帧"
                continue
            first = ctx['work'] / '视频' / seg['上一生成段编号'] / '实际尾帧.png'
        prompt = (ROOT / seg['_文件']).with_name('视频提示词.txt').read_text(encoding='utf-8')
        req = {'workflow_id': 'API-G01-图生视频-Wan2.2万相基础版',
               'input_values': {'ref_image_0': data_url(first, 'image/png'), 'prompt': prompt,
                                'seed_2': int(hashlib.sha256(sid.encode()).hexdigest()[:12], 16),
                                'value': W, 'Number': '5'},
               '_mock': {'首帧': str(first)}}
        out = ctx['work'] / '视频' / sid / '原始视频.mp4'
        if ctx['runner'].run('视频', sid, req, out):
            tail = out.with_name('实际尾帧.png')
            if not tail.exists():
                sh('ffmpeg', '-y', '-v', 'error', '-sseof', '-0.3', '-i', str(out),
                   '-update', '1', '-frames:v', '99', str(tail))


def stage_compose(ctx):
    out_dir = ctx['work'] / '成片'
    seg_dir = out_dir / '分段'
    seg_dir.mkdir(parents=True, exist_ok=True)
    concat, srt, t0, used, holes = [], [], 0, 0, []
    for seg in ctx['段']:
        sid = seg['生成段编号']
        job = ctx['runner'].task('视频', sid)
        timing = ctx['排时'][sid]
        dest = seg_dir / f'{sid}.mp4'
        if job and job['状态'] == '完成':
            video, dur = ['-i', job['文件']], job['时长毫秒']
            used += 1
        else:                                                   # 灰卡占位，保持整集顺序和时长
            video, dur = ['-f', 'lavfi', '-i', f'color=c=0x404040:s={W}x{H}:r={FPS}:d={CLIP_MS/1000}'], CLIP_MS
            holes.append(sid)
        placed = timing['台词引用'] if job and job['状态'] == '完成' else []
        dur = max(dur, timing['所需毫秒']) if placed else dur   # 仅演练模式会出现超长：冻结尾帧补足
        args, labels, flt = list(video), [], []
        for i, ref in enumerate(placed, 1):
            args += ['-i', ctx['runner'].task('配音', ref['台词编号'])['文件']]
            flt.append(f"[{i}:a]adelay={ref['开始毫秒']}:all=1[a{i}]")
            labels.append(f'[a{i}]')
            line = ctx['台词'][ref['台词编号']]
            srt.append((t0 + ref['开始毫秒'], t0 + ref['开始毫秒'] + ref['音频终点毫秒'],
                        f"{line['说话人']}：{line['台词原文']}"))
        if labels:
            flt.append(''.join(labels) + f'amix=inputs={len(labels)}:normalize=0,apad[aout]')
        else:
            args += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono']
            flt.append('[1:a]anull[aout]')
        flt.append(f'[0:v]tpad=stop_mode=clone:stop_duration=10[vout]')
        sh('ffmpeg', '-y', '-v', 'error', *args, '-filter_complex', ';'.join(flt),
           '-map', '[vout]', '-map', '[aout]', '-t', f'{dur/1000:.3f}', '-r', str(FPS),
           '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-ar', '48000', '-ac', '1', str(dest))
        concat.append(f"file '{dest}'")
        t0 += probe_ms(dest)
    (out_dir / '拼接清单.txt').write_text('\n'.join(concat) + '\n', encoding='utf-8')

    def ts(ms):
        return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
    (out_dir / '字幕.srt').write_text(''.join(f'{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n'
                                            for i, (a, b, t) in enumerate(srt, 1)), encoding='utf-8')
    final = out_dir / f"{ctx['集号']}_预览.mp4"
    sh('ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(out_dir / '拼接清单.txt'),
       '-i', str(out_dir / '字幕.srt'), '-map', '0', '-map', '1', '-c', 'copy', '-c:s', 'mov_text',
       '-metadata:s:s:0', 'language=chi', str(final))
    ctx['成片'] = {'文件': str(final), '时长毫秒': probe_ms(final), '实际视频段': used, '占位段': holes}


# ---------------------------------------------------------------- 入口

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('批次', type=Path)
    ap.add_argument('--工作目录', required=True, type=Path)
    ap.add_argument('--演练', action='store_true',
                    help='放宽三道闸门（说话人待确认、首帧待检查、对白超长），只为看整集预览')
    ap.add_argument('--提交后中断', type=int, default=None, metavar='N',
                    help='本次累计提交 N 个任务后模拟进程退出，用来验证续跑')
    a = ap.parse_args()
    work = a.工作目录.resolve()
    if work.is_relative_to(ROOT.parent):
        ap.error('工作目录必须在项目之外，例如 /tmp 下')
    for tool in ('ffmpeg', 'ffprobe', 'say'):
        if not shutil.which(tool):
            ap.error(f'缺少 {tool}')
    work.mkdir(parents=True, exist_ok=True)

    batch = read(a.批次)
    ident = hashlib.sha256(a.批次.read_bytes() + (ROOT / batch['台词清单']).read_bytes()).hexdigest()
    meta = work / '批次标识.json'
    if meta.exists() and read(meta) != {'批次': ident, '演练': a.演练}:
        raise SystemExit('批次清单、台词清单或演练模式已变化，请换一个新的工作目录')
    save(meta, {'批次': ident, '演练': a.演练})

    segs = []
    for item in batch['生成段']:                                 # 顺序只认批次清单
        seg = read(ROOT / item['文件'])
        seg['_文件'] = item['文件']
        segs.append(seg)
    lines = {d['台词编号']: d for d in read(ROOT / batch['台词清单'])['台词']}
    used = list(dict.fromkeys(r['台词编号'] for s in segs for r in s['台词引用']))
    ctx = {'work': work, '段': segs, '台词': lines, '用到的台词': used, '集号': batch['集号'],
           '演练': a.演练, '阻塞': {},
           'runner': Runner(work, MockZealman(work / '模拟服务端.json'), a.提交后中断)}

    for name, fn in (('配音', stage_audio), ('排时', stage_timing), ('视频', stage_video), ('合成', stage_compose)):
        fn(ctx)
        print(f'[{name}] 完成，本次累计提交 {ctx["runner"].submits}')

    st = ctx['runner'].state
    report = {
        '模式': '演练（三道闸门已放宽）' if a.演练 else '严格（与正式生产同规则）',
        '生成段': len(segs), '用到的台词': len(used),
        '配音完成': sum(j['状态'] == '完成' for j in st.get('配音', {}).values()),
        '排时超长段': sorted(k for k, v in ctx['排时'].items() if v['问题'] and v['问题'].startswith('对白需')),
        '视频完成': sum(j['状态'] == '完成' for j in st.get('视频', {}).values()),
        '本次提交': ctx['runner'].submits,
        '阻塞原因统计': {},
        '成片': ctx['成片'],
    }
    for why in ctx['阻塞'].values():
        key = why.split(' ')[0] if why.startswith(('等待', '缺配音')) else why.split('，')[0] if why.startswith('对白需') else why
        key = '对白超长需重排' if key.startswith('对白需') else key
        report['阻塞原因统计'][key] = report['阻塞原因统计'].get(key, 0) + 1
    save(work / '报告.json', {**report, '阻塞明细': ctx['阻塞']})
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
