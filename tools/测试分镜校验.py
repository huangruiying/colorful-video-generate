#!/usr/bin/env python3
"""只对本地样例进行正反例检查，不生成媒体、不改项目样例。"""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('storyboard_audit', Path(__file__).with_name('校验分镜输入.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
BATCH = 'src/main/resources/创作资料/共用设定/分镜输入规范/示例/完整场景_EP01第一场/批次清单.json'


class AuditCases(unittest.TestCase):
    """针对静态数据错误核查拒绝行为，所有变更只发生在内存。"""
    def prepare(self):
        audit = module.Audit()
        batch = audit.read(BATCH)
        first = batch['生成段'][0]['文件']
        segment = copy.deepcopy(audit.read(first))
        original_read = audit.read
        audit.read = lambda value: segment if value == first else original_read(value)
        return audit, segment

    def test_full_scene_passes_static_checks(self):
        audit = module.Audit()
        audit.run(BATCH)
        self.assertEqual([], audit.errors)
        self.assertTrue(audit.warnings)

    def test_omitted_dialogue_is_detected_against_script(self):
        audit = module.Audit()
        batch = audit.read(BATCH)
        voices = audit.read(batch['台词清单'])
        voices['台词'] = voices['台词'][1:]
        original_read = audit.read
        audit.read = lambda value: voices if value == batch['台词清单'] else original_read(value)
        audit.run(BATCH)
        self.assertTrue(any('台词未进入台词清单' in x for x in audit.errors))

    def test_screen_text_with_stale_source_is_rejected(self):
        """屏幕文字分类必须引用当前正文，不能用旧文本豁免对白检查。"""
        audit = module.Audit()
        batch = audit.read(BATCH)
        batch['非配音文字'] = [{'原文行号': 22, '原文整行': '过期消息', '呈现方式': '屏幕文字', '分类依据': '测试消息'}]
        original_read = audit.read
        audit.read = lambda value: batch if value == BATCH else original_read(value)
        audit.run(BATCH)
        self.assertTrue(any('非配音文字原文行不符' in x for x in audit.errors))

    def test_screen_text_cannot_duplicate_dialogue(self):
        """同一句不能同时作为配音和屏幕文字重复登记。"""
        audit = module.Audit()
        batch = audit.read(BATCH)
        voice = audit.read(batch['台词清单'])['台词'][0]
        batch['非配音文字'] = [{'原文行号': voice['原文行号'], '原文整行': voice['原文整行'], '呈现方式': '屏幕文字', '分类依据': '测试重复'}]
        original_read = audit.read
        audit.read = lambda value: batch if value == BATCH else original_read(value)
        audit.run(BATCH)
        self.assertTrue(any('非配音文字与台词' in x for x in audit.errors))

    def test_action_outside_duration_is_rejected(self):
        audit, segment = self.prepare()
        segment['动作时间轴'][0]['结束毫秒'] = 6000
        audit.run(BATCH)
        self.assertTrue(any('时间越界' in x for x in audit.errors))

    def test_missing_original_line_is_rejected(self):
        audit, segment = self.prepare()
        segment['原文覆盖行'] = []
        audit.run(BATCH)
        self.assertTrue(any('未映射行' in x for x in audit.errors))

    def test_stale_source_hash_is_rejected(self):
        audit, segment = self.prepare()
        segment['剧本来源']['SHA256'] = '0' * 64
        audit.run(BATCH)
        self.assertTrue(any('SHA256不符' in x for x in audit.errors))

    def test_picture_pass_without_file_is_rejected(self):
        audit, segment = self.prepare()
        segment['检查状态']['图片'] = '通过'
        audit.run(BATCH)
        self.assertTrue(any('无图片却标为通过' in x for x in audit.errors))

    def test_approval_without_record_is_rejected(self):
        audit, segment = self.prepare()
        segment['检查状态']['人工确认'] = '已确认'
        audit.run(BATCH)
        self.assertTrue(any('人工批准缺少记录' in x for x in audit.errors))

    def test_prompt_drift_is_rejected(self):
        audit, segment = self.prepare()
        segment['镜头'] = '与导出文本不同的新镜头'
        audit.run(BATCH)
        self.assertTrue(any('视频提示词与固定模板不一致' in x for x in audit.errors))


if __name__ == '__main__':
    unittest.main()
