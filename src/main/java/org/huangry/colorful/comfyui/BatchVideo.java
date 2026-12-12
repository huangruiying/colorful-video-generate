package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;

import javax.imageio.ImageIO;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/**
 * 根据已校验的分镜，将指定生成段按批次顺序发往 ZEALMAN。
 * 同镜续段读取前段已生成视频的实际尾帧，沿用原任务编号续跑。
 */
final class BatchVideo {
    /** 校验批次，按清单顺序处理已授权生成段并输出跳过原因。 */
    static void run(Path root, Path batch, JSONObject manifest, URI base, Set<String> requested) throws Exception {
        // 1. 全批静态校验通过后才允许提交，校验顺序与命令行编号无关。
        TimingWriteback.validate(root, batch, false);
        Path directory = batch.getParent();
        Map<String, Path> paths = new LinkedHashMap<>();
        for (Object item : manifest.getJSONArray("生成段")) {
            JSONObject entry = (JSONObject) item;
            Path path = root.resolve(entry.getString("文件")).toRealPath();
            if (!path.startsWith(directory)) {
                throw new IOException("生成段文件不属于当前批次");
            }
            JSONObject segment = JSON.parseObject(Files.readString(path));
            paths.put(identifier(segment.getString("生成段编号")), path);
        }
        if (!paths.keySet().containsAll(requested)) {
            throw new IOException("指定的生成段未全部出现在批次清单中");
        }
        // 2. 逐段检查首帧与配音排时，已选定的前段完成后才处理其续段。
        var client = new ZealmanTask(base);
        Path videos = directory.resolve("视频");
        for (var entry : paths.entrySet()) {
            String id = entry.getKey();
            if (!requested.contains(id)) {
                continue;
            }
            JSONObject segment = JSON.parseObject(Files.readString(entry.getValue()));
            if (!segment.getJSONArray("台词引用").isEmpty()
                    && !"已按实际配音核对".equals(segment.getString("时间安排依据"))) {
                System.out.println(id + " 跳过，需先完成配音排时回填");
                continue;
            }
            if (!"通过".equals(segment.getJSONObject("检查状态").getString("图片"))) {
                System.out.println(id + " 跳过，首帧尚未通过检查");
                continue;
            }
            Path frame = firstFrame(root, videos, segment);
            if (frame == null) {
                System.out.println(id + " 跳过，等待前段实际尾帧");
                continue;
            }
            Path prompt = entry.getValue().resolveSibling("视频提示词.txt");
            JSONObject request = request(id, segment, frame, Files.readString(prompt));
            // 3. 下载并验证本段视频，从成品提取尾帧供后续段使用。
            Path output = videos.resolve(id);
            JSONObject result = client.run(output, request, "video");
            extractTail(output.resolve(result.getString("文件")), output.resolve("实际尾帧.png"));
            System.out.println(id + " 视频和实际尾帧已保存");
        }
    }

    /** 普通段使用已检查首帧，同镜续段使用前段实际生成视频的尾帧。 */
    private static Path firstFrame(Path root, Path videos, JSONObject segment) throws IOException {
        if ("同镜续段".equals(segment.getString("承接方式"))) {
            Path previous = videos.resolve(identifier(segment.getString("上一生成段编号")));
            Path state = previous.resolve("状态.json");
            Path frame = previous.resolve("实际尾帧.png");
            if (!Files.isRegularFile(state) || !Files.isRegularFile(frame)) {
                return null;
            }
            JSONObject record = JSON.parseObject(Files.readString(state));
            if (!"完成".equals(record.getString("状态"))
                    || !Files.isRegularFile(previous.resolve(record.getString("文件")))) {
                return null;
            }
            return frame.toRealPath();
        }
        Path frame = root.resolve(segment.getJSONObject("首帧").getString("图片")).toRealPath();
        if (!frame.startsWith(root)) {
            throw new IOException("首帧图片不在模块内");
        }
        return frame;
    }

    /** 按已验证的视频接口构造请求，保持每段重跑的种子一致。 */
    private static JSONObject request(String id, JSONObject segment, Path frame, String prompt) throws IOException {
        if (segment.getIntValue("目标时长毫秒") != 5000 || prompt.isBlank()) {
            throw new IOException(id + " 只支持已导出提示词的 5 秒生成段");
        }
        byte[] png = Files.readAllBytes(frame);
        if (png.length < 8 || png[0] != (byte) 0x89 || png[1] != 'P' || png[2] != 'N'
                || png[3] != 'G' || ImageIO.read(frame.toFile()) == null) {
            throw new IOException(id + " 首帧必须为可读取的 PNG");
        }
        JSONObject size = segment.getJSONObject("画面规格");
        return new JSONObject(Map.of("workflow_id", "API-G01-图生视频-Wan2.2万相基础版",
                "input_values", Map.of("ref_image_0", "data:image/png;base64,"
                                + Base64.getEncoder().encodeToString(png), "prompt", prompt,
                        "seed_2", Integer.toUnsignedLong(id.hashCode()),
                        "value", Math.max(size.getIntValue("目标宽"), size.getIntValue("目标高")), "Number", "5")));
    }

    /** 反转末尾一秒并取第一帧，提取实际解码的最后一帧。 */
    private static void extractTail(Path video, Path target) throws Exception {
        Path temporary = Files.createTempFile(target.getParent(), "尾帧-", ".png");
        try {
            if (new ProcessBuilder("ffmpeg", "-nostdin", "-y", "-v", "error", "-sseof", "-1",
                    "-i", video.toString(), "-an", "-vf", "reverse", "-frames:v", "1",
                    "-update", "1", temporary.toString()).inheritIO().start().waitFor() != 0
                    || ImageIO.read(temporary.toFile()) == null) {
                throw new IOException("尾帧提取失败：" + video);
            }
            Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(temporary);
        }
    }

    /** 检查会成为视频输出目录名的生成段编号。 */
    private static String identifier(String id) throws IOException {
        if (id == null || !id.matches("[A-Za-z0-9_-]+")) {
            throw new IOException("生成段编号无效");
        }
        return id;
    }
}
