#!/usr/bin/env python3
"""校验本地分镜批次，按固定模板导出文本；不联网、不生成媒体、不批准内容。

支持本项目四份Schema用到的类型、字段、枚举、数值和数组约束，不是通用JSON Schema引擎。
"""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1]
SPEC = MODULE / 'src/main/resources/创作资料/共用设定/分镜输入规范'


def render_prompt(segment):
    """从JSON导出唯一的六节视频提示词，不在文本里偷偷增加新动作。"""
    planned = '时间为暂定编排，配音后需重新核对。' if segment['时间安排依据'] == '暂定' else '时间已按实际配音核对，视频模型是否精确遵循仍需验证。'
    roles = '\n'.join(f"{x['人物']}（{x['画面关系']}）：{x['状态']}。" for x in segment['镜头人物'])
    actions = '\n'.join(f"{x['开始毫秒']/1000:.1f}—{x['结束毫秒']/1000:.1f}秒：{x['人物']}，{x['动作']}。" for x in segment['动作时间轴'])
    ends = '\n'.join(f"{x['人物']}：{x['状态']}。" for x in segment['结束状态'])
    return ('【画面基准】\n' + segment['首帧']['图片描述'] + '\n\n【镜头】\n' + segment['镜头']
            + '\n\n【动作时间轴】\n' + planned + '\n' + actions + '\n\n【其他人物】\n' + roles
            + '\n\n【结束画面】\n' + ends + '\n\n【限制】\n保持人物外貌、服装、场景布局和道具一致；画外人物不强行入画。'
            '不增加原文没有的剧情、人物或字幕，不要求视频接口生成对白；说话动作不等于精确口型同步。\n')


class Audit:
    """收集格式和跨文件问题；检查通过不代表人工内容批准。"""
    def __init__(self):
        self.errors = []
        self.warnings = []

    def require(self, condition, message):
        if not condition:
            self.errors.append(message)
        return condition

    def path(self, value):
        """只允许模块内路径，防止导出文本覆盖项目外文件。"""
        if not isinstance(value, str) or not value:
            raise ValueError('文件路径必须是非空字符串')
        p = (MODULE / value).resolve()
        if not p.is_relative_to(MODULE):
            raise ValueError('路径越出模块：' + value)
        return p

    def read(self, value):
        return json.loads(self.path(value).read_text(encoding='utf-8'))

    def schema(self, value, spec, label):
        """检查规范采用的Schema关键字；未知关键字不被当成已验证。"""
        types = spec.get('type')
        if types:
            types = [types] if isinstance(types, str) else types
            valid = any((t == 'object' and isinstance(value, dict)) or (t == 'array' and isinstance(value, list))
                        or (t == 'string' and isinstance(value, str)) or (t == 'integer' and type(value) is int)
                        or (t == 'boolean' and type(value) is bool) or (t == 'null' and value is None) for t in types)
            if not self.require(valid, label + ' 类型错误'):
                return
        if 'const' in spec:
            self.require(value == spec['const'], label + ' 常量不符')
        if 'enum' in spec:
            self.require(value in spec['enum'], label + ' 枚举不符')
        if isinstance(value, dict):
            for key in spec.get('required', []):
                self.require(key in value, label + ' 缺字段：' + key)
            props = spec.get('properties', {})
            if spec.get('additionalProperties') is False:
                self.require(not (set(value) - set(props)), label + ' 有未知字段：' + str(set(value) - set(props)))
            for key, item in value.items():
                if key in props:
                    self.schema(item, props[key], label + '.' + key)
        if isinstance(value, list):
            self.require(len(value) >= spec.get('minItems', 0), label + ' 数组过短')
            for index, item in enumerate(value):
                self.schema(item, spec.get('items', {}), f'{label}[{index}]')
        if isinstance(value, str):
            self.require(len(value) >= spec.get('minLength', 0), label + ' 文本过短')
            if 'pattern' in spec:
                self.require(re.search(spec['pattern'], value) is not None, label + ' 格式不符')
        if type(value) is int:
            if 'minimum' in spec:
                self.require(value >= spec['minimum'], label + ' 数值过小')
            if 'exclusiveMinimum' in spec:
                self.require(value > spec['exclusiveMinimum'], label + ' 数值应更大')
            if 'multipleOf' in spec:
                self.require(value % spec['multipleOf'] == 0, label + ' 时间刻度不符')

    def file_hash(self, path, expected, label):
        data = self.path(path).read_bytes()
        self.require(hashlib.sha256(data).hexdigest() == expected, label + ' SHA256不符，来源已变更')
        return data

    def source(self, source, label):
        data = self.file_hash(source['文件'], source['SHA256'], label)
        lines = data.decode('utf-8').splitlines()
        a, b = source['起始行'], source['结束行']
        self.require(1 <= a <= b <= len(lines), label + ' 行号越界')
        self.require('\n'.join(lines[a-1:b]) == source['原文'], label + ' 原文引用不一致')
        return lines

    def run(self, batch_path, export=False):
        """读取清单后检查引用、时序、来源、素材和文本；只显式export时写txt。"""
        schemas = {name: json.loads((SPEC / name).read_text()) for name in ['批次清单结构.schema.json', '生成段结构.schema.json', '台词清单结构.schema.json', '图片生成任务结构.schema.json']}
        batch = self.read(batch_path)
        self.schema(batch, schemas['批次清单结构.schema.json'], '批次')
        if self.errors:
            return
        raw = self.file_hash(batch['剧本文件'], batch['剧本SHA256'], '批次正文')
        lines = raw.decode('utf-8').splitlines()
        start, end = batch['原文范围']['起始行'], batch['原文范围']['结束行']
        self.require(1 <= start <= end <= len(lines), '批次原文范围错误')
        voices = self.read(batch['台词清单'])
        self.schema(voices, schemas['台词清单结构.schema.json'], '台词清单')
        if self.errors:
            return
        voice_map = {x['台词编号']: x for x in voices['台词']}
        self.require(len(voice_map) == len(voices['台词']), '台词编号重复')
        for voice in voices['台词']:
            li = voice['原文行号']
            self.require(voice['剧本文件'] == batch['剧本文件'], '台词来源不属于本批次正文')
            self.require(1 <= li <= len(lines) and lines[li-1] == voice['原文整行'], voice['台词编号'] + ' 原文行不符')
            speech = re.fullmatch(r'(?:([^：]+)：)?“(.+)”', voice['原文整行'])
            self.require(speech is not None and speech.group(2) == voice['台词原文'], voice['台词编号'] + ' 台词被改写或引用格式不支持')
            if speech and speech.group(1):
                self.require(speech.group(1) == voice['说话人'] and voice['说话人依据'] == '原文明确', voice['台词编号'] + ' 说话人不符')
            elif speech:
                self.require(voice['说话人依据'] == '上下文推断待确认', voice['台词编号'] + ' 未署名台词不能当作明确说话人')
                self.warnings.append(voice['台词编号'] + ' 原文未署名，说话人需结合上下文确认')
            self.path(voice['参考音频']).read_bytes()
            if voice['实际音频'] is None:
                self.require(voice['实际时长毫秒'] is None, voice['台词编号'] + ' 没有音频却填写实测时长')
            else:
                self.path(voice['实际音频']).read_bytes()
                self.require(type(voice['实际时长毫秒']) is int and voice['实际时长毫秒'] > 0, voice['台词编号'] + ' 有音频但未测时')
        spoken_lines = {li for li in range(start, end+1) if re.fullmatch(r'(?:([^：]+)：)?“(.+)”', lines[li-1])}
        listed_lines = {v['原文行号'] for v in voices['台词']}
        # 核对屏幕文字的原文分类：显式登记，保留来源覆盖，不生成角色配音。
        screen_lines = set()
        for text in batch.get('非配音文字', []):
            li = text['原文行号']
            self.require(1 <= li <= len(lines) and lines[li-1] == text['原文整行'], '非配音文字原文行不符')
            self.require(li not in listed_lines and li not in screen_lines, '非配音文字与台词或其他登记重复')
            screen_lines.add(li)
        self.require(spoken_lines <= listed_lines | screen_lines, '正文中有台词未进入台词清单：' + str(sorted(spoken_lines - listed_lines - screen_lines)))
        ids, segments, coverage, used, intervals = [], [], set(), set(), {}
        for entry in batch['生成段']:
            segment = self.read(entry['文件'])
            task = self.read(entry['图片任务'])
            self.schema(segment, schemas['生成段结构.schema.json'], entry['编号'])
            self.schema(task, schemas['图片生成任务结构.schema.json'], entry['编号'] + '.图片任务')
            if self.errors:
                return
            ident = segment['生成段编号']
            ids.append(ident)
            segments.append(segment)
            self.require(ident == entry['编号'] == task['生成段编号'], '清单、生成段、图片任务编号不一致')
            self.require(segment['集号'] == batch['集号'], ident + ' 集号不一致')
            self.require(self.path(task['生成段JSON']) == self.path(entry['文件']), ident + ' 图片任务引用了其他段')
            self.require(segment['剧本来源']['文件'] == batch['剧本文件'], ident + ' 正文来源不一致')
            self.source(segment['剧本来源'], ident)
            for context in segment['上下文来源']:
                self.source(context, ident + ' 上下文')
            for li in segment['原文覆盖行']:
                self.require(start <= li <= end and segment['剧本来源']['起始行'] <= li <= segment['剧本来源']['结束行'], ident + ' 覆盖行不在引用范围')
                coverage.add(li)
            for setting in segment['采用设定文件']:
                self.path(setting).read_bytes()
            for material in segment['素材引用']:
                self.file_hash(material['文件'], material['SHA256'], ident + material['素材编号'])
            for reference in segment['首帧']['参考图片'] + task['参考图片']:
                self.path(reference).read_bytes()
            self.require(segment['首帧']['参考图片'] == task['参考图片'], ident + ' 图片任务与段参考图不一致')
            self.require(segment['画面规格']['目标宽'] == task['目标宽'] and segment['画面规格']['目标高'] == task['目标高'], ident + ' 图片尺寸配置不一致')
            self.path(task['目标输出文件'])
            self.path(segment['输出目录'])
            previous = {}
            roles = {x['人物'] for x in segment['镜头人物']}
            for action in segment['动作时间轴']:
                a, b = action['开始毫秒'], action['结束毫秒']
                self.require(0 <= a < b <= segment['目标时长毫秒'], ident + ' 动作时间越界或倒序')
                self.require(a >= previous.get(action['人物'], 0), ident + ' 同人物动作时间重叠')
                self.require(action['人物'] in roles, ident + ' 动作人物缺少画面关系')
                previous[action['人物']] = b
            for ref in segment['台词引用']:
                vid = ref['台词编号']
                self.require(vid in voice_map, ident + ' 台词引用不存在')
                if vid not in voice_map:
                    continue
                used.add(vid)
                vals = [ref['开始毫秒'], ref['音频起点毫秒'], ref['音频终点毫秒']]
                voice = voice_map[vid]
                if voice['实际音频'] is None:
                    self.require(all(v is None for v in vals), ident + ' 未生成配音却填写精确播放安排')
                elif all(type(v) is int for v in vals):
                    at, a, b = vals
                    self.require(0 <= a < b <= voice['实际时长毫秒'] and at + b - a <= segment['目标时长毫秒'], ident + ' 配音区间越界')
                    intervals.setdefault(vid, []).append((a, b))
                else:
                    self.warnings.append(ident + ' 配音已有，时间安排尚未完成')
            frame = segment['首帧']['图片']
            self.require(frame == task['实际输出文件'], ident + ' 首帧与图片任务实际文件不一致')
            if frame is None:
                self.require(not segment['首帧']['已核对实际图片'] and not task['已核对生成图片'], ident + ' 无图片却声称已核对')
                self.require(segment['检查状态']['图片'] != '通过' and task['状态'] != '通过', ident + ' 无图片却标为通过')
            else:
                self.require(task['生成工具'] is not None, ident + ' 有图片但未记录实际生成工具')
                img = self.path(frame).read_bytes()
                png = len(img) >= 24 and img[:8] == b'\x89PNG\r\n\x1a\n'
                self.require(png, ident + ' 首帧不是PNG')
                if task['状态'] == '通过':
                    self.require(task['当前采用版本'] is not None and segment['检查状态']['图片'] == '通过', ident + ' 图片采用版本或阶段状态缺失')
                if png and task['状态'] == '通过':
                    width, height = struct.unpack('>II', img[16:24])
                    self.require((width, height) == (task['目标宽'], task['目标高']), ident + ' 通过图片尺寸不符合任务')
                if segment['检查状态']['图片'] == '通过':
                    self.require(task['状态'] == '通过' and task['已核对生成图片'] and segment['首帧']['已核对实际图片'], ident + ' 图片通过状态不一致')
            check = segment['检查状态']
            if check['人工确认'] == '已确认':
                self.require(check['确认记录'] is not None, ident + ' 人工批准缺少记录')
                if check['确认记录'] is not None:
                    self.path(check['确认记录']).read_bytes()
            if segment['时间安排依据'] == '已按实际配音核对':
                self.require(all(voice_map[x['台词编号']]['实际音频'] is not None and x['开始毫秒'] is not None for x in segment['台词引用']), ident + ' 声称按实测配音却缺测量或播放位置')
            desc = self.path(task['图片描述文件'])
            prompt = self.path(entry['文件']).parent / '视频提示词.txt'
            if export:
                desc.parent.mkdir(parents=True, exist_ok=True)
                # 不接受将描述路径指向Java、JSON或参考素材；仅导出约定同段TXT。
                self.require(desc == self.path(entry['文件']).parent / '首帧图片描述.txt', ident + ' 描述输出位置不安全')
                if not self.errors:
                    desc.write_text(segment['首帧']['图片描述'] + '\n', encoding='utf-8')
                    prompt.write_text(render_prompt(segment), encoding='utf-8')
            if desc.exists():
                self.require(desc.read_text() == segment['首帧']['图片描述'] + '\n', ident + ' 首帧描述与JSON不一致')
            else:
                self.errors.append(ident + ' 缺少首帧图片描述')
            if prompt.exists():
                self.require(prompt.read_text() == render_prompt(segment), ident + ' 视频提示词与固定模板不一致')
            else:
                self.errors.append(ident + ' 缺少视频提示词')
            if segment['状态'] != '待审阅':
                self.warnings.append(ident + ' 为草案或待确认，不表示可提交生成')
        self.require(len(ids) == len(set(ids)), '生成段编号重复')
        for index, segment in enumerate(segments):
            self.require(segment['上一生成段编号'] == (ids[index-1] if index else None), segment['生成段编号'] + ' 前段连接错误')
            self.require(segment['下一生成段编号'] == (ids[index+1] if index+1 < len(ids) else None), segment['生成段编号'] + ' 后段连接错误')
            if segment['承接方式'] == '同镜续段' and segment['前段结束画面'] is None:
                self.warnings.append(segment['生成段编号'] + ' 同镜连续尚无前段实际尾帧，当前只能做计划草案')
        needed = {li for li in range(start, end+1) if lines[li-1].strip()}
        self.require(needed <= coverage, '原文有未映射行：' + str(sorted(needed - coverage)))
        missing = set(voice_map) - used
        self.require(missing == set(batch['尚未安排台词']), '尚未安排台词清单与实际引用不一致')
        for vid, slices in intervals.items():
            pos = 0
            for a, b in sorted(slices):
                self.require(a == pos, vid + ' 跨段音频重叠或遗漏')
                pos = b
            self.require(pos == voice_map[vid]['实际时长毫秒'], vid + ' 音频未完整安排')
        self.warnings.append('通过只代表静态检查；图片、动作、台词表达、剪辑语义仍需视觉或人工审阅。')


def main():
    """从单个批次恢复检查；不扫描或执行其他生产任务。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', required=True, help='模块根目录相对路径或模块内绝对路径')
    parser.add_argument('--export', action='store_true', help='从JSON导出本段描述与视频提示词TXT，不生成媒体')
    args = parser.parse_args()
    audit = Audit()
    try:
        audit.run(args.batch, args.export)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        audit.errors.append('无法完成检查：' + str(error))
    for warning in audit.warnings:
        print('待注意：' + warning)
    for error in audit.errors:
        print('错误：' + error)
    print('FAIL' if audit.errors else 'PASS（静态检查，不代表批准或媒体生成成功）')
    return 1 if audit.errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
