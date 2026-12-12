package org.huangry.colorful.comfyui;

import com.alibaba.fastjson.JSONObject;
import com.alibaba.fastjson.JSONArray;
import org.springframework.web.client.RestTemplate;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Base64;

public class AudioTest {

    // ==================== 配置参数 ====================

    private static final String BASE_URL =
            "https://uu1120144-vnbsazdwckihqfads0grv3qiifvtxwfc-79644d9d3348.westd.seetacloud.com:8443";

    private static final String WORKFLOW_ID =
            "API-N2-单人声音克隆FishAudioS2pro";

    // 角色参考音频
    private static final String AUDIO_PATH = "/Users/huangry/Documents/newlink-code/code/colorful-mgmt/colorful-boot/src/test/java/org/huangry/colorful/geo/boot/voice/mom.flac";

    // 人物台词（测试示例）
    private static final String PROMPT = "你不是说下楼扔垃圾吗？";

    // 轮询间隔
    private static final long POLL_INTERVAL = 5000L;

    private static final int MAX_POLL_COUNT = 180;

    // ==================== 执行逻辑 ====================

    public static void main(String[] args) throws Exception {

        long startTime = System.currentTimeMillis();
        RestTemplate restTemplate = new RestTemplate();

        // 1. 读取参考音频
        byte[] audioBytes = Files.readAllBytes(Paths.get(AUDIO_PATH));
        String base64 = Base64.getEncoder().encodeToString(audioBytes);

        // 2. 构建请求
        JSONObject inputs = new JSONObject();
        inputs.put("ref_audio_0", "data:audio/flac;base64," + base64);
        inputs.put("prompt_2", PROMPT);

        JSONObject request = new JSONObject();
        request.put("workflow_id", WORKFLOW_ID);
        request.put("input_values", inputs);

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);

        // 3. 提交任务
        String responseBody = restTemplate.postForObject(
                BASE_URL + "/api/workflow/generate",
                new HttpEntity<>(request.toJSONString(), headers),
                String.class
        );

        JSONObject response = JSONObject.parseObject(responseBody);

        if (response == null || !response.getBooleanValue("success")) {
            throw new RuntimeException("提交失败：" + response);
        }

        String promptId = response.getString("prompt_id");

        if (promptId == null || promptId.isEmpty()) {
            throw new RuntimeException("未获取到任务ID");
        }

        System.out.println("提交成功：" + promptId);

        // 4. 轮询生成结果
        for (int i = 0; i < MAX_POLL_COUNT; i++) {

            Thread.sleep(POLL_INTERVAL);

            String resultBody = restTemplate.getForObject(
                    BASE_URL + "/api/workflow/result?prompt_id={id}",
                    String.class,
                    promptId
            );

            JSONObject result = JSONObject.parseObject(resultBody);

            if (result == null || !result.getBooleanValue("success")) {
                throw new RuntimeException("生成失败：" + result);
            }

            if (result.getBooleanValue("pending")) {
                System.out.println("音频生成中...");
                continue;
            }

            // 5. 获取音频结果
            JSONArray results = result.getJSONArray("results");

            if (results == null || results.isEmpty()) {
                throw new RuntimeException("无生成结果：" + result);
            }

            for (int j = 0; j < results.size(); j++) {

                JSONObject item = results.getJSONObject(j);

                if (!"audio".equals(item.getString("type"))) {
                    continue;
                }

                String audioUrl = item.getString("url");

                if (audioUrl == null || audioUrl.isEmpty()) {
                    continue;
                }

                if (!audioUrl.startsWith("http")) {
                    audioUrl = BASE_URL + audioUrl;
                }

                // 6. 下载音频，保留实际文件格式
                byte[] output = restTemplate.getForObject(
                        audioUrl, byte[].class);

                if (output == null || output.length == 0) {
                    throw new RuntimeException("音频下载失败");
                }

                String filename = Paths.get(
                        java.net.URI.create(audioUrl).getPath()
                ).getFileName().toString();

                Files.write(Paths.get(filename), output);

                System.out.println("下载成功：" + filename);
                System.out.println("总耗时：" +
                        (System.currentTimeMillis() - startTime) / 1000
                        + "秒");

                return;
            }

            throw new RuntimeException("未找到音频：" + result);
        }

        throw new RuntimeException("任务超时：" + promptId);
    }
}