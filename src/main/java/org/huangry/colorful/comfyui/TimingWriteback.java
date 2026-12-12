package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;
import com.alibaba.fastjson.serializer.SerializerFeature;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 将已完成的配音和可完整容纳的对白排时写回批次。
 * 使用项目校验器导出提示词，失败时恢复此次涉及的文件。
 */
final class TimingWriteback {
    /** 核对已生成音频及排时，更新台词清单和对应生成段。 */
    static void apply(Path root, Path batch, JSONObject manifest, JSONObject plan) throws Exception {
        Path directory = batch.getParent();
        Path lineFile = batchPath(directory, root.resolve(manifest.getString("台词清单")));
        JSONObject voiceList = read(lineFile);
        Map<String, JSONObject> voices = new HashMap<>();
        for (Object item : voiceList.getJSONArray("台词")) {
            JSONObject voice = (JSONObject) item;
            voices.put(voice.getString("台词编号"), voice);
        }

        // 1. 统计台词跨段引用。跨段台词须人工确认各段取用区间。
        Map<Path, JSONObject> segments = new LinkedHashMap<>();
        Map<String, Integer> occurrences = new HashMap<>();
        for (Object item : manifest.getJSONArray("生成段")) {
            Path path = batchPath(directory, root.resolve(((JSONObject) item).getString("文件")));
            JSONObject segment = read(path);
            segments.put(path, segment);
            for (Object value : segment.getJSONArray("台词引用")) {
                occurrences.merge(((JSONObject) value).getString("台词编号"), 1, Integer::sum);
            }
        }

        // 2. 只回填能完整排下、且有可读取配音记录的生成段。
        Map<Path, JSONObject> changes = new LinkedHashMap<>();
        for (var entry : segments.entrySet()) {
            JSONObject segment = entry.getValue();
            JSONObject timing = plan.getJSONObject(segment.getString("生成段编号"));
            var refs = segment.getJSONArray("台词引用");
            if (refs.isEmpty() || timing.getString("问题") != null) {
                continue;
            }
            if (refs.stream().anyMatch(value ->
                    occurrences.get(((JSONObject) value).getString("台词编号")) != 1)) {
                System.out.println(segment.getString("生成段编号") + " 含跨段对白，需确认取用区间");
                continue;
            }
            for (int index = 0; index < refs.size(); index++) {
                JSONObject ref = refs.getJSONObject(index);
                JSONObject placement = timing.getJSONArray("台词引用").getJSONObject(index);
                String id = ref.getString("台词编号");
                JSONObject voice = voices.get(id);
                Path audioDirectory = directory.resolve("音频").resolve(id);
                JSONObject record = read(batchPath(directory, audioDirectory.resolve("状态.json")));
                Path audio = batchPath(directory, audioDirectory.resolve(record.getString("文件")));
                long duration = record.getLongValue("时长毫秒");
                if (!id.equals(placement.getString("台词编号")) || !"完成".equals(record.getString("状态"))
                        || duration != placement.getLongValue("音频终点毫秒")
                        || !"原文明确".equals(voice.getString("说话人依据"))) {
                    throw new IOException("配音记录与当前排时不一致：" + id);
                }
                voice.put("实际音频", root.relativize(audio).toString());
                voice.put("实际时长毫秒", duration);
                for (String field : List.of("开始毫秒", "音频起点毫秒", "音频终点毫秒")) {
                    ref.put(field, placement.get(field));
                }
            }
            segment.put("时间安排依据", "已按实际配音核对");
            changes.put(entry.getKey(), segment);
        }
        int count = changes.size();
        if (count == 0) {
            System.out.println("没有满足回填条件的生成段");
            return;
        }
        changes.put(lineFile, voiceList);

        // 3. 写入前保存本次 JSON 和导出文本，校验失败时恢复。
        Map<Path, byte[]> originals = new LinkedHashMap<>();
        for (Path path : changes.keySet()) {
            originals.put(path, Files.readAllBytes(path));
        }
        for (Path path : segments.keySet()) {
            for (String name : List.of("视频提示词.txt", "首帧图片描述.txt")) {
                Path target = path.resolveSibling(name);
                originals.put(target, Files.exists(target) ? Files.readAllBytes(batchPath(directory, target)) : null);
            }
        }
        try {
            for (var change : changes.entrySet()) {
                Files.writeString(change.getKey(), JSON.toJSONString(change.getValue(),
                        SerializerFeature.WriteMapNullValue, SerializerFeature.PrettyFormat) + "\n");
            }
            validate(root, batch, true);
            validate(root, batch, false);
        } catch (Exception failure) {
            for (var original : originals.entrySet()) {
                try {
                    if (original.getValue() == null) {
                        Files.deleteIfExists(original.getKey());
                    } else {
                        Files.write(original.getKey(), original.getValue());
                    }
                } catch (IOException restoreFailure) {
                    failure.addSuppressed(restoreFailure);
                }
            }
            throw failure;
        }
        System.out.println("已回填并校验 " + count + " 段");
    }

    /** 调用项目原有校验器，先导出，再单独静态复核。 */
    static void validate(Path root, Path batch, boolean export) throws Exception {
        var command = new java.util.ArrayList<>(List.of("python3", "tools/校验分镜输入.py",
                "--batch", root.relativize(batch).toString()));
        if (export) {
            command.add("--export");
        }
        if (new ProcessBuilder(command).directory(root.toFile()).inheritIO().start().waitFor() != 0) {
            throw new IOException("分镜校验失败");
        }
    }

    /** 解析该批次的 JSON 文件。 */
    private static JSONObject read(Path path) throws IOException {
        return JSON.parseObject(Files.readString(path));
    }

    /** 确保回填引用属于当前批次，避免改写其他版本的素材。 */
    private static Path batchPath(Path directory, Path path) throws IOException {
        Path real = path.toRealPath();
        if (!real.startsWith(directory) || !Files.isRegularFile(real)) {
            throw new IOException("批次文件路径无效：" + path);
        }
        return real;
    }
}
