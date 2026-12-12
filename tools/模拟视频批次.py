#!/usr/bin/env python3
"""离线演练视频提交与恢复。只写仓库外的模拟记录，不发网络请求。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PNG = b'\x89PNG\r\n\x1a\n'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, data):
    """原子保存模拟服务状态或本地任务状态。"""
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)


class MockWorkflow:
    """校验项目请求结构，用独立文件模拟服务端任务和轮询状态。"""

    def __init__(self, path):
        self.path = path
        self.jobs = read(path) if path.exists() else {}

    def generate(self, request):
        inputs = request['input_values']
        prefix, encoded = inputs['ref_image_0'].split(',', 1)
        if (not request['workflow_id'] or prefix != 'data:image/png;base64'
                or not base64.b64decode(encoded, validate=True).startswith(PNG)
                or not inputs['prompt'].strip() or type(inputs['seed_2']) is not int
                or inputs['value'] != 832 or inputs['Number'] != '5'):
            raise ValueError('视频请求不符合项目已验证的参数约定')
        prompt_id = f'mock-{len(self.jobs) + 1:06}'
        self.jobs[prompt_id] = 0
        save(self.path, self.jobs)
        return {'success': True, 'prompt_id': prompt_id}

    def result(self, prompt_id):
        self.jobs[prompt_id] += 1
        save(self.path, self.jobs)
        pending = self.jobs[prompt_id] == 1
        return {'success': True, 'pending': pending, 'results': [] if pending else [
            {'type': 'video', 'url': f'mock://video/{prompt_id}'}]}


def run(batch_path, state_dir, stop_after_submit):
    """按清单演练，已有任务只查询，遇实际尾帧依赖就等待。"""
    state_dir.mkdir(parents=True, exist_ok=True)
    batch = read(batch_path)
    journal = state_dir / '调度记录.json'
    identity = hashlib.sha256(batch_path.read_bytes()).hexdigest()
    state = read(journal) if journal.exists() else {'批次': identity, '任务': {}}
    if state['批次'] != identity:
        raise ValueError('批次清单已变化，请用新的模拟记录目录')
    service = MockWorkflow(state_dir / '模拟服务记录.json')
    jobs = state['任务']
    counts = dict(完成=0, 已完成跳过=0, 图片未通过=0, 等待实际尾帧=0,
                  本次提交=0, 本次查询=0, 受理未知=0)
    for item in batch['生成段']:
        ident = item['编号']
        segment_path = ROOT / item['文件']
        segment = read(segment_path)
        if ident in jobs:
            job = jobs[ident]
            if job['状态'] == '模拟完成':
                counts['已完成跳过'] += 1
                continue
            if not job['prompt_id']:
                counts['受理未知'] += 1
                continue
        else:
            if segment['承接方式'] == '同镜续段' and not segment['前段结束画面']:
                counts['等待实际尾帧'] += 1
                continue
            task = read(ROOT / item['图片任务'])
            image = segment['首帧']['图片']
            if (not image or segment['检查状态']['图片'] != '通过'
                    or task['状态'] != '通过' or task['实际输出文件'] != image):
                counts['图片未通过'] += 1
                continue
            if segment['目标时长毫秒'] != 5000:
                raise ValueError(f'{ident} 使用了未经验证的视频时长')
            image_bytes = (ROOT / image).read_bytes()
            prompt_path = segment_path.with_name('视频提示词.txt')
            prompt = prompt_path.read_text(encoding='utf-8')
            seed = int(hashlib.sha256(ident.encode()).hexdigest()[:12], 16)
            job = jobs[ident] = {'状态': '受理未知', 'prompt_id': None,
                                  '首帧': image, '种子': seed}
            save(journal, state)
            response = service.generate({'workflow_id': 'API-G01-图生视频-Wan2.2万相基础版',
                                         'input_values': {
                'ref_image_0': 'data:image/png;base64,' + base64.b64encode(image_bytes).decode(),
                'prompt': prompt, 'seed_2': seed, 'value': 832, 'Number': '5'}})
            job.update(状态='已受理', prompt_id=response['prompt_id'])
            save(journal, state)
            counts['本次提交'] += 1
            if stop_after_submit:
                break
        for _ in range(2):
            response = service.result(job['prompt_id'])
            counts['本次查询'] += 1
            if not response['pending']:
                video = next(result['url'] for result in response['results']
                             if result['type'] == 'video' and result['url'])
                job.update(状态='模拟完成', 模拟结果=video)
                save(journal, state)
                counts['完成'] += 1
                break
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('批次', type=Path)
    parser.add_argument('--state-dir', required=True, type=Path)
    parser.add_argument('--stop-after-submit', action='store_true')
    args = parser.parse_args()
    if args.state_dir.resolve().is_relative_to(ROOT.parent):
        parser.error('模拟记录目录必须在项目之外，例如 /tmp 下的新目录')
    run(args.批次, args.state_dir, args.stop_after_submit)
