package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;

import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * 按批次清单生成指定范围的角色配音，并导出实测排时建议。
 * 默认只读已有任务记录。使用 --提交 才调用生成服务。
 */
public final class BatchDubbing {
    private static final Pattern SAFE_ID = Pattern.compile("[A-Za-z0-9_-]+");

    /** 从模块根目录启动，传入批次、服务地址和可选的付费提交台词编号。 */
    public static void main(String[] args) throws Exception {
        boolean produce = args.length == 3 && "--批量生产".equals(args[2]);
        boolean compose = args.length == 2 && "--合成".equals(args[1]);
        boolean applyTiming = args.length == 2 && "--回填排时".equals(args[1]);
        boolean inspectOnly = args.length == 2 && "--检查".equals(args[1]);
        if (args.length < 2 || (args.length > 2 && !produce && (args.length < 4 || !java.util.Set.of("--提交", "--生成视频").contains(args[2])))) {
            throw new IllegalArgumentException("用法：BatchDubbing <批次清单> <服务地址> [--提交 <台词编号>... | --生成视频 <生成段编号>... | --批量生产]，或 BatchDubbing <批次清单> --检查|--回填排时|--合成");
        }
        Path root = Path.of("").toRealPath();
        Path batch = Path.of(args[0]).toRealPath();
        if (!batch.startsWith(root) || !"批次清单.json".equals(batch.getFileName().toString())) {
            throw new IllegalArgumentException("从模块根目录传入模块内的批次清单");
        }
        JSONObject manifest = read(batch);
        if (args.length > 2 && "--生成视频".equals(args[2])) {
            BatchVideo.run(root, batch, manifest, URI.create(args[1]),
                    new java.util.LinkedHashSet<>(java.util.Arrays.asList(args).subList(3, args.length)));
            return;
        }
        Map<String, JSONObject> lines = new LinkedHashMap<>();
        for (Object value : read(input(root, manifest.getString("台词清单"))).getJSONArray("台词")) {
            JSONObject line = (JSONObject) value;
            lines.put(identifier(line.getString("台词编号")), line);
        }
        if (compose) {
            BatchCompose.run(root, batch, manifest, lines);
            return;
        }
        if (inspectOnly || produce) {
            System.out.println(MaterialCheck.inspect(root, batch.getParent(), manifest, lines).toJSONString());
            if (inspectOnly) {
                return;
            }
            TimingWriteback.validate(root, batch, false);
        }
        // 1. 在首笔付费提交前核对所有指定台词及参考文件。
        Map<String, JSONObject> requests = new LinkedHashMap<>();
        var selected = produce ? lines.keySet() : java.util.Arrays.asList(args).subList(Math.min(3, args.length), args.length);
        for (String item : selected) {
            String id = identifier(item);
            JSONObject line = lines.get(id);
            if (produce && (!"原文明确".equals(line.getString("说话人依据"))
                    || line.getString("参考音频") == null
                    || !Files.isRegularFile(root.resolve(line.getString("参考音频"))))) {
                continue;
            }
            if (line == null || !"原文明确".equals(line.getString("说话人依据"))) {
                throw new IllegalArgumentException("台词不存在或说话人待确认：" + id);
            }
            byte[] reference = Files.readAllBytes(input(root, line.getString("参考音频")));
            requests.put(id, new JSONObject(Map.of(
                    "workflow_id", "API-N2-单人声音克隆FishAudioS2pro",
                    "input_values", Map.of("ref_audio_0",
                            "data:audio/flac;base64," + Base64.getEncoder().encodeToString(reference),
                            "prompt_2", line.getString("台词原文")))));
        }
        // 2. 按明确指定的编号提交或恢复，并将配音写入批次的音频目录。
        var client = applyTiming ? null : new ZealmanTask(URI.create(args[1]));
        for (var request : requests.entrySet()) {
            Path directory = batch.getParent().resolve("音频").resolve(request.getKey());
            System.out.println("处理台词 " + request.getKey());
            JSONObject result = client.run(directory, request.getValue(), "audio");
            System.out.println("音频实测 " + result.getLongValue("时长毫秒") + " 毫秒");
        }
        // 3. 汇总本批次已有实测记录，登记缺配音和超时长的生成段。
        JSONObject plan = new JSONObject(true);
        var segmentIds = new java.util.LinkedHashSet<String>();
        for (Object value : manifest.getJSONArray("生成段")) {
            JSONObject segment = read(input(root, ((JSONObject) value).getString("文件")));
            segmentIds.add(segment.getString("生成段编号"));
            plan.put(segment.getString("生成段编号"), timing(segment, batch.getParent().resolve("音频")));
        }
        Path path = batch.getParent().resolve("检查记录/排时建议.json");
        Files.createDirectories(path.getParent());
        ZealmanTask.write(path, plan);
        System.out.println("排时建议已保存到 " + path);
        if (applyTiming || produce) {
            TimingWriteback.apply(root, batch, manifest, plan);
        }
        if (produce) {
            // 4. 使用重新导出的提示词生成可用段，再用回填后的台词清单合成。
            BatchVideo.run(root, batch, manifest, URI.create(args[1]), segmentIds);
            main(new String[]{args[0], "--合成"});
        }
    }

    /** 按 100 毫秒刻度放置整句对白，记录缺配音和超长，保留完整语音。 */
    private static JSONObject timing(JSONObject segment, Path audio) throws Exception {
        var placements = new com.alibaba.fastjson.JSONArray();
        long cursor = 300;
        String problem = null;
        for (Object value : segment.getJSONArray("台词引用")) {
            String id = identifier(((JSONObject) value).getString("台词编号"));
            Path directory = audio.resolve(id);
            Path journal = directory.resolve("状态.json");
            JSONObject state = Files.exists(journal) ? read(journal) : new JSONObject();
            long duration = state.getLongValue("时长毫秒");
            // 只有落盘完成且文件仍存在的配音才参与排时。
            if (!"完成".equals(state.getString("状态")) || duration <= 0
                    || !Files.isRegularFile(directory.resolve(state.getString("文件")))) {
                problem = "缺配音 " + id;
                break;
            }
            long start = ((cursor + 99) / 100) * 100;
            placements.add(new JSONObject(Map.of("台词编号", id, "开始毫秒", start,
                    "音频起点毫秒", 0, "音频终点毫秒", duration)));
            cursor = start + duration + 250;
        }
        long required = placements.isEmpty() ? 0 : cursor - 250 + 300;
        if (problem == null && required > segment.getLongValue("目标时长毫秒")) {
            problem = "对白需 " + required + " 毫秒，需重新编排";
        }
        JSONObject result = new JSONObject();
        result.put("台词引用", placements);
        result.put("所需毫秒", required);
        result.put("问题", problem);
        return result;
    }

    /** 解析 UTF-8 JSON 文件。 */
    private static JSONObject read(Path path) throws Exception {
        return JSON.parseObject(Files.readString(path));
    }

    /** 按模块根解析输入路径，并拒绝指向模块外的文件。 */
    private static Path input(Path root, String name) throws Exception {
        Path path = root.resolve(name).toRealPath();
        if (!path.startsWith(root) || !Files.isRegularFile(path)) {
            throw new IllegalArgumentException("无效的批次输入路径");
        }
        return path;
    }

    /** 检查用于文件路径的台词编号。 */
    private static String identifier(String id) {
        if (id == null || !SAFE_ID.matcher(id).matches()) {
            throw new IllegalArgumentException("无效的台词编号");
        }
        return id;
    }
}
