package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 按批次顺序混合已生成的视频和对白，并生成可切换字幕。
 * 缺片或对白未排好时报告段号，保留已有成片。
 */
final class BatchCompose {
    private record Voice(Path audio, long start, long from, long duration, String text) {}
    private record Clip(Path video, long duration, List<Voice> voices) {}

    /** 检查全部输入后，统一分段格式并拼接交付文件。 */
    static void run(Path root, Path batch, JSONObject manifest, Map<String, JSONObject> lines) throws Exception {
        TimingWriteback.validate(root, batch, false);
        // 1. 逐段核对视频和对白，提前汇总缺失输入。
        Path directory = batch.getParent();
        List<Clip> clips = new ArrayList<>();
        List<String> blockers = new ArrayList<>();
        for (Object item : manifest.getJSONArray("生成段")) {
            Path file = root.resolve(((JSONObject) item).getString("文件")).toRealPath();
            JSONObject segment = JSON.parseObject(Files.readString(file));
            String id = identifier(segment.getString("生成段编号"));
            try {
                clips.add(loadClip(root, directory, id, segment, lines));
            } catch (IOException issue) {
                blockers.add(id + " " + issue.getMessage());
            }
        }
        if (!blockers.isEmpty() || clips.isEmpty()) {
            throw new IOException("整集合成缺少可用输入\n" + String.join("\n", blockers));
        }
        // 2. 混合分段并按实际拼接的 PCM 样本数累计字幕时间。
        Path output = directory.resolve("成片");
        Files.createDirectories(output);
        Path work = Files.createTempDirectory(output, "合成-");
        try {
            StringBuilder concat = new StringBuilder();
            StringBuilder subtitles = new StringBuilder();
            Path joinedAudio = work.resolve("对白.pcm");
            Files.createFile(joinedAudio);
            long elapsed = 0;
            int sequence = 0;
            for (int index = 0; index < clips.size(); index++) {
                Clip clip = clips.get(index);
                String name = "clip-" + index + ".mkv";
                Path mixed = work.resolve(name);
                Path audio = work.resolve("clip-" + index + ".pcm");
                mix(clip, mixed, audio);
                try (var joined = Files.newOutputStream(joinedAudio, java.nio.file.StandardOpenOption.APPEND)) {
                    Files.copy(audio, joined);
                }
                concat.append("file '").append(name).append("'\n");
                for (Voice voice : clip.voices()) {
                    long start = elapsed + voice.start();
                    subtitles.append(++sequence).append('\n').append(timestamp(start)).append(" --> ")
                            .append(timestamp(start + voice.duration())).append('\n')
                            .append(voice.text()).append("\n\n");
                }
                elapsed += Files.size(audio) / 96;
            }
            // 3. 封装 MP4 与字幕轨，FFmpeg 完成后才替换对外成片。
            Files.writeString(work.resolve("concat.txt"), concat.toString());
            Path subtitle = work.resolve("字幕.srt");
            Files.writeString(subtitle, subtitles.toString());
            Path movie = work.resolve("整集.mp4");
            var command = new ArrayList<>(List.of("ffmpeg", "-nostdin", "-v", "error", "-f", "concat",
                    "-safe", "1", "-i", work.resolve("concat.txt").toString(),
                    "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", joinedAudio.toString()));
            if (!subtitles.isEmpty()) {
                command.addAll(List.of("-i", subtitle.toString(), "-map", "0:v:0", "-map", "1:a:0",
                        "-map", "2:0", "-c:v", "copy", "-c:a", "aac", "-c:s", "mov_text", "-metadata:s:s:0", "language=chi"));
            } else {
                command.addAll(List.of("-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac"));
            }
            command.addAll(List.of("-movflags", "+faststart", movie.toString()));
            execute(command);
            Path target = output.resolve("整集.mp4");
            Files.move(subtitle, output.resolve("字幕.srt"), StandardCopyOption.REPLACE_EXISTING);
            Files.move(movie, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            System.out.println("成片已保存：" + target);
        } finally {
            try (var paths = Files.list(work)) {
                for (Path path : paths.toList()) {
                    Files.deleteIfExists(path);
                }
            }
            Files.deleteIfExists(work);
        }
    }

    /** 读取已完成视频及台词清单中所选配音，核对播放区间。 */
    private static Clip loadClip(Path root, Path batch, String id, JSONObject segment,
                                 Map<String, JSONObject> lines) throws Exception {
        Path directory = batch.resolve("视频").resolve(id);
        Path state = directory.resolve("状态.json");
        if (!Files.isRegularFile(state)) {
            throw new IOException("缺少已完成的视频");
        }
        JSONObject job = JSON.parseObject(Files.readString(state));
        if (!"完成".equals(job.getString("状态"))) {
            throw new IOException("视频尚未完成");
        }
        Path video = local(directory, job.getString("文件"));
        long length = duration(video);
        var voices = new ArrayList<Voice>();
        for (Object value : segment.getJSONArray("台词引用")) {
            JSONObject reference = (JSONObject) value;
            JSONObject line = lines.get(reference.getString("台词编号"));
            if (line == null || reference.get("开始毫秒") == null || reference.get("音频起点毫秒") == null
                    || reference.get("音频终点毫秒") == null) {
                throw new IOException("缺少配音或播放区间");
            }
            Path audio = local(root, line.getString("实际音频"));
            long start = reference.getLongValue("开始毫秒");
            long from = reference.getLongValue("音频起点毫秒");
            long end = reference.getLongValue("音频终点毫秒");
            if (start < 0 || from < 0 || end <= from || end > duration(audio) || start + end - from > length) {
                throw new IOException("对白区间超出实际音视频时长");
            }
            String text = (line.getString("说话人") + "：" + line.getString("台词原文"))
                    .replaceAll("[\\r\\n]+", " ");
            voices.add(new Voice(audio, start, from, end - from, text));
        }
        return new Clip(video, length, voices);
    }

    /** 先按引用区间截取对白，再对齐段内位置并编码为统一格式。 */
    private static void mix(Clip clip, Path output, Path audio) throws Exception {
        var command = new ArrayList<>(List.of("ffmpeg", "-nostdin", "-v", "error", "-i", clip.video().toString()));
        var filters = new ArrayList<String>();
        var labels = new StringBuilder();
        for (int index = 0; index < clip.voices().size(); index++) {
            Voice voice = clip.voices().get(index);
            int input = index + 1;
            command.addAll(List.of("-i", voice.audio().toString()));
            String label = "[a" + input + "]";
            labels.append(label);
            filters.add("[" + input + ":a]atrim=start=" + seconds(voice.from())
                    + ":duration=" + seconds(voice.duration()) + ",asetpts=PTS-STARTPTS,adelay="
                    + voice.start() + ":all=1" + label);
        }
        if (labels.isEmpty()) {
            command.addAll(List.of("-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"));
            filters.add("[1:a]anull[audio]");
        } else {
            filters.add(labels + "amix=inputs=" + clip.voices().size() + ":normalize=0,apad[audio]");
        }
        command.addAll(List.of("-filter_complex", String.join(";", filters), "-map", "0:v:0", "-an", "-vf", "scale=832:480:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                        + "pad=832:480:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24",
                "-t", seconds(clip.duration()), "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt",
                "yuv420p", output.toString(), "-map", "[audio]", "-t", seconds(clip.duration()),
                "-ar", "48000", "-ac", "1", "-f", "s16le", audio.toString()));
        execute(command);
    }

    /** 测量文件当前实际时长，拒绝空或无效媒体。 */
    private static long duration(Path media) throws Exception {
        var probe = new ProcessBuilder("ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", media.toString())
                .redirectError(ProcessBuilder.Redirect.INHERIT).start();
        String output;
        try (var stream = probe.getInputStream()) {
            output = new String(stream.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8).strip();
        }
        if (probe.waitFor() != 0 || !output.matches("[0-9]+(?:\\.[0-9]+)?")) {
            throw new IOException("无法测量媒体：" + media.getFileName());
        }
        long millis = Math.round(Double.parseDouble(output) * 1000);
        if (millis <= 0) {
            throw new IOException("媒体时长无效：" + media.getFileName());
        }
        return millis;
    }

    /** 验证引用路径在指定目录内且文件存在。 */
    private static Path local(Path directory, String name) throws IOException {
        if (name == null || !Files.isRegularFile(directory.resolve(name))) {
            throw new IOException("媒体文件缺失");
        }
        Path path = directory.resolve(name).toRealPath();
        if (!path.startsWith(directory.toRealPath())) {
            throw new IOException("媒体文件超出指定目录");
        }
        return path;
    }

    /** 验证会成为视频目录名的生成段编号。 */
    private static String identifier(String id) throws IOException {
        if (id == null || !id.matches("[A-Za-z0-9_-]+")) {
            throw new IOException("生成段编号无效");
        }
        return id;
    }

    /** 执行 FFmpeg，并将退出失败视为本次合成失败。 */
    private static void execute(List<String> command) throws Exception {
        if (new ProcessBuilder(command).inheritIO().start().waitFor() != 0) {
            throw new IOException("FFmpeg 合成失败");
        }
    }

    /** 将毫秒格式化为 FFmpeg 秒数。 */
    private static String seconds(long millis) {
        return String.format(Locale.ROOT, "%d.%03d", millis / 1000, millis % 1000);
    }

    /** 将累计毫秒格式化为 SRT 时间。 */
    private static String timestamp(long millis) {
        return String.format(Locale.ROOT, "%02d:%02d:%02d,%03d",
                millis / 3_600_000, millis / 60_000 % 60, millis / 1000 % 60, millis % 1000);
    }
}
