package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONArray;
import com.alibaba.fastjson.JSONObject;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

/**
 * 离线检查批次中的配音和视频输入，按台词及生成段编号报告缺项。
 * 检查只读取项目文件，真实媒体与排时仍由生产步骤验证。
 */
final class MaterialCheck {
    /** 汇总可提交配音的台词，以及每个生成段的本地输入问题。 */
    static JSONObject inspect(Path root, Path batch, JSONObject manifest, Map<String, JSONObject> lines)
            throws IOException {
        // 1. 检查说话人和参考音频，保留待确认台词的编号。
        var audioIssues = new JSONObject(true);
        for (var entry : lines.entrySet()) {
            var line = entry.getValue();
            if (!"原文明确".equals(line.getString("说话人依据"))) {
                audioIssues.put(entry.getKey(), "说话人待确认");
            } else if (!exists(root, line.getString("参考音频"))) {
                audioIssues.put(entry.getKey(), "参考音频缺失");
            }
        }
        // 2. 核对生成段引用的台词、首帧和提示词。
        var segmentIssues = new JSONObject(true);
        var segments = manifest.getJSONArray("生成段");
        for (Object value : segments) {
            JSONObject item = (JSONObject) value;
            String file = item.getString("文件");
            if (!exists(root, file)) {
                segmentIssues.put(file, "生成段文件缺失");
                continue;
            }
            Path path = root.resolve(file).toRealPath();
            JSONObject segment = JSON.parseObject(Files.readString(path));
            JSONArray issues = segmentIssues(root, batch, path, segment, lines, audioIssues);
            if (!issues.isEmpty()) {
                segmentIssues.put(segment.getString("生成段编号"), issues);
            }
        }
        // 3. 输出检查结果，供操作者按编号定位需要处理的素材。
        return new JSONObject(Map.of("台词总数", lines.size(), "配音输入齐全", lines.size() - audioIssues.size(),
                "生成段总数", segments.size(), "台词问题", audioIssues, "生成段问题", segmentIssues));
    }

    /** 检查段内对白依赖、首帧状态及是否已有导出的提示词。 */
    private static JSONArray segmentIssues(Path root, Path batch, Path path, JSONObject segment,
                                           Map<String, JSONObject> lines, JSONObject audioIssues) throws IOException {
        var issues = new JSONArray();
        for (Object value : segment.getJSONArray("台词引用")) {
            String id = ((JSONObject) value).getString("台词编号");
            if (!lines.containsKey(id)) {
                issues.add("台词清单缺少 " + id);
            } else if (audioIssues.containsKey(id)) {
                issues.add(id + " " + audioIssues.getString(id));
            } else {
                issues.add("需核对实测配音及排时 " + id);
            }
        }
        // 同镜续段从前段成品取首帧，静态检查记录这一运行时依赖。
        if ("同镜续段".equals(segment.getString("承接方式"))) {
            issues.add("需要前段实际尾帧 " + segment.getString("上一生成段编号"));
        } else if (!exists(root, segment.getJSONObject("首帧").getString("图片"))) {
            issues.add("首帧文件缺失");
        }
        if (!"通过".equals(segment.getJSONObject("检查状态").getString("图片"))) {
            issues.add("首帧未通过检查");
        }
        if (!path.startsWith(batch) || !exists(root,
                root.relativize(path.resolveSibling("视频提示词.txt")).toString())) {
            issues.add("视频提示词缺失");
        }
        return issues;
    }

    /** 判断批次引用是否指向模块内实际存在的文件。 */
    private static boolean exists(Path root, String file) throws IOException {
        if (file == null || file.isBlank()) {
            return false;
        }
        Path path = root.resolve(file);
        return Files.isRegularFile(path) && path.toRealPath().startsWith(root);
    }
}
