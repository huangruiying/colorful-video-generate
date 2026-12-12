package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.util.UriComponentsBuilder;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.Map;

/**
 * 提交或恢复单个 ZEALMAN 生成任务，下载媒体并实测时长。
 * 调用方提供任务记录目录和目标媒体类型，负责审核输入及后续排时。
 */
final class ZealmanTask {
    private final URI base;
    private final RestTemplate client;

    /** 配置 HTTP 超时，并禁用跳转，防止重发提交或下载到其他站点。 */
    ZealmanTask(URI base) {
        if (!("http".equals(base.getScheme()) || "https".equals(base.getScheme()))
                || base.getHost() == null || base.getUserInfo() != null
                || base.getQuery() != null || base.getFragment() != null
                || !(base.getPath().isEmpty() || "/".equals(base.getPath()))) {
            throw new IllegalArgumentException("服务地址须为 HTTP 或 HTTPS 站点根地址");
        }
        this.base = base;
        var factory = new SimpleClientHttpRequestFactory() {
            @Override
            protected void prepareConnection(HttpURLConnection connection, String method) throws IOException {
                super.prepareConnection(connection, method);
                connection.setInstanceFollowRedirects(false);
            }
        };
        factory.setConnectTimeout(10_000);
        factory.setReadTimeout(60_000);
        client = new RestTemplate(factory);
    }

    /** 按任务目录加锁，输入变化或受理状态不明时停下，保留原有恢复记录。 */
    JSONObject run(Path directory, JSONObject request, String type) throws Exception {
        Files.createDirectories(directory);
        try (var lockFile = FileChannel.open(directory.resolve("任务锁"), StandardOpenOption.CREATE,
                StandardOpenOption.WRITE); var lock = lockFile.tryLock()) {
            if (lock == null) {
                throw new IOException("该任务正在运行");
            }
            Path journal = directory.resolve("状态.json");
            String fingerprint = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(JSON.toJSONBytes(java.util.List.of(base.resolve("/").toString(), type, request), com.alibaba.fastjson.serializer.SerializerFeature.MapSortField)));
            // 1. 根据请求摘要识别既有任务，避免换素材后沿用旧结果。
            JSONObject state = Files.exists(journal)
                    ? JSON.parseObject(Files.readString(journal)) : new JSONObject();
            if (!state.isEmpty() && !fingerprint.equals(state.getString("请求摘要"))) {
                throw new IOException("服务地址或请求内容已变化，请检查既有任务");
            }
            // 2. 首次提交前登记受理未知，续跑时只使用已保存的任务编号。
            if (!Files.exists(journal)) {
                state.put("请求摘要", fingerprint);
                state.put("状态", "受理未知");
                write(journal, state);
                String id = submit(request);
                state.put("prompt_id", id);
                state.put("状态", "已受理");
                write(journal, state);
            }
            String id = state.getString("prompt_id");
            if (id == null || id.isBlank()) {
                throw new IOException("任务受理情况未知，请核对服务面板和任务记录");
            }
            // 3. 已验证的文件可复用，文件缺失时按原任务编号重新下载。
            if ("完成".equals(state.getString("状态"))
                    && Files.isRegularFile(directory.resolve(state.getString("文件")))) {
                return state;
            }
            URI output = awaitOutput(id, type);
            Path part = directory.resolve("媒体.part");
            download(output, part, type);
            JSONObject media = inspect(part, type);
            String filename = "媒体." + media.getString("扩展名");
            Files.move(part, directory.resolve(filename), StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING);
            state.put("文件", filename);
            state.put("时长毫秒", media.getLongValue("时长毫秒"));
            state.put("状态", "完成");
            write(journal, state);
            return state;
        }
    }

    /** 提交 JSON 请求，仅接受明确成功且带任务编号的响应。 */
    private String submit(JSONObject request) throws IOException {
        var response = client.exchange(
                org.springframework.http.RequestEntity.post(base.resolve("/api/workflow/generate"))
                        .contentType(MediaType.APPLICATION_JSON).body(request.toJSONString()), String.class);
        JSONObject result = requireSuccess(response);
        String id = result.getString("prompt_id");
        if (id == null || id.isBlank()) {
            throw new IOException("提交响应缺少任务编号");
        }
        return id;
    }

    /** 根据任务编号查询，完成后只选与当前任务一致的媒体结果。 */
    private URI awaitOutput(String id, String type) throws Exception {
        URI query = UriComponentsBuilder.fromUri(base.resolve("/api/workflow/result"))
                .queryParam("prompt_id", "{id}").encode().buildAndExpand(id).toUri();
        for (int attempt = 0; attempt < 180; attempt++) {
            JSONObject response = requireSuccess(client.getForEntity(query, String.class));
            Object pending = response.get("pending");
            // 只有明确处理中才等待，缺字段或完成无媒体均需核对服务响应。
            if (Boolean.TRUE.equals(pending)) {
                Thread.sleep(10_000);
                continue;
            }
            var results = response.getJSONArray("results");
            if (Boolean.FALSE.equals(pending) && results != null) {
                for (int index = 0; index < results.size(); index++) {
                    JSONObject media = results.getJSONObject(index);
                    String url = media.getString("url");
                    if (type.equals(media.getString("type")) && url != null && !url.isBlank()) {
                        return base.resolve(url);
                    }
                }
            }
            throw new IOException("任务结束或响应异常，未取得有效的" + type + "输出");
        }
        throw new IOException("等待超时，续跑时将按原任务编号查询");
    }

    /** 核对 HTTP 状态及接口明确返回的成功标记。 */
    private static JSONObject requireSuccess(org.springframework.http.ResponseEntity<String> response)
            throws IOException {
        JSONObject result = response.getBody() == null ? null : JSON.parseObject(response.getBody());
        if (!response.getStatusCode().is2xxSuccessful() || result == null
                || !Boolean.TRUE.equals(result.get("success"))) {
            throw new IOException("ZEALMAN 接口未返回成功");
        }
        return result;
    }

    /** 流式保存同源的媒体输出，检查响应状态和类型。 */
    private void download(URI output, Path part, String type) throws IOException {
        if (!base.getScheme().equals(output.getScheme()) || !base.getAuthority().equals(output.getAuthority())
                || output.getUserInfo() != null) {
            throw new IOException("媒体下载地址与服务地址不同源");
        }
        client.execute(output, org.springframework.http.HttpMethod.GET, null, response -> {
            MediaType contentType = response.getHeaders().getContentType();
            if (!response.getStatusCode().is2xxSuccessful() || contentType == null
                    || !(type.equals(contentType.getType())
                    || MediaType.APPLICATION_OCTET_STREAM.includes(contentType))) {
                throw new IOException("下载响应不是预期媒体");
            }
            return Files.copy(response.getBody(), part, StandardCopyOption.REPLACE_EXISTING);
        });
    }

    /** 用 ffprobe 核对媒体轨道和容器，并向上取整实测时长，给对白留足时间。 */
    private static JSONObject inspect(Path path, String type) throws Exception {
        var process = new ProcessBuilder("ffprobe", "-v", "error", "-show_entries",
                "stream=codec_type:format=duration,format_name", "-of", "json", path.toString())
                .redirectError(ProcessBuilder.Redirect.INHERIT).start();
        JSONObject probe;
        try (var output = process.getInputStream()) {
            probe = JSON.parseObject(output.readAllBytes(), JSONObject.class);
        }
        if (process.waitFor() != 0 || probe == null || probe.getJSONArray("streams") == null
                || probe.getJSONArray("streams").stream().noneMatch(
                        stream -> type.equals(((JSONObject) stream).getString("codec_type")))) {
            throw new IOException("文件缺少有效的" + type + "轨道");
        }
        JSONObject format = probe.getJSONObject("format");
        double duration = format.getDoubleValue("duration");
        String container = format.getString("format_name");
        String extension = container.startsWith("mov,mp4,") ? ("audio".equals(type) ? "m4a" : "mp4")
                : Map.of("wav", "wav", "flac", "flac", "mp3", "mp3", "ogg", "ogg").get(container);
        if (!Double.isFinite(duration) || duration <= 0 || extension == null) {
            throw new IOException("媒体时长或容器格式无效");
        }
        return new JSONObject(Map.of("时长毫秒", (long) Math.ceil(duration * 1000), "扩展名", extension));
    }

    /** 原子替换恢复记录，避免进程中断留下半份 JSON。 */
    static void write(Path target, JSONObject state) throws IOException {
        Path pending = target.resolveSibling(target.getFileName() + ".tmp");
        Files.writeString(pending, state.toJSONString());
        Files.move(pending, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    }
}
