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

public class VideoTest {

    // ==================== 配置参数 ====================

    // 服务地址
    private static final String BASE_URL =
            "https://uu1120144-vnbsazdwckihqfads0grv3qiifvtxwfc-79644d9d3348.westd.seetacloud.com:8443";

    // 工作流
    private static final String WORKFLOW_ID =
            "API-G01-图生视频-Wan2.2万相基础版";




    private static final String IMAGE_PATH = "/Users/huangry/Documents/newlink-code/code/colorful-mgmt/colorful-boot/src/test/java/org/huangry/colorful/geo/boot/EP01_S07_003.png";

    private static final String OUTPUT_PATH = "/Users/huangry/Documents/newlink-code/code/colorful-mgmt/colorful-boot/src/test/java/org/huangry/colorful/geo/boot/EP01_S07_003.mp4";

    private static final String PROMPT =
            "满满双手推动小凳子，将凳子摆放在纸箱后面，豆豆在旁边惊喜地看着。保持人物外貌、服装、纸箱和客厅背景不变，固定镜头，极简Q版漫画风格。";



    // 随机种子
    private static final long SEED = 147581827454151L;

    // 分辨率（长边）
    private static final int RESOLUTION = 832;

    // 视频时长（秒）
    private static final String DURATION = "5";

    // 轮询间隔（毫秒）
    private static final long POLL_INTERVAL = 10000L;

    // 最大轮询次数
    private static final int MAX_POLL_COUNT = 180;

    // ==================== 执行逻辑 ====================

    public static void main(String[] args) throws Exception {

        long startTime = System.currentTimeMillis();
        RestTemplate restTemplate = new RestTemplate();

        // 1. 图片转 Base64
        byte[] imageBytes = Files.readAllBytes(Paths.get(IMAGE_PATH));
        String base64 = Base64.getEncoder().encodeToString(imageBytes);

        // 2. 构建请求参数
        JSONObject inputs = new JSONObject();
        inputs.put("ref_image_0", "data:image/png;base64," + base64);
        inputs.put("prompt", PROMPT);
        inputs.put("seed_2", SEED);
        inputs.put("value", RESOLUTION);
        inputs.put("Number", DURATION);

        JSONObject request = new JSONObject();
        request.put("workflow_id", WORKFLOW_ID);
        request.put("input_values", inputs);

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);

        HttpEntity<String> entity =
                new HttpEntity<>(request.toJSONString(), headers);

        // 3. 提交生成任务
        System.out.println("开始提交视频生成任务...");

        String responseBody = restTemplate.postForObject(
                BASE_URL + "/api/workflow/generate",
                entity,
                String.class
        );

        JSONObject response = JSONObject.parseObject(responseBody);

        if (response == null || !response.getBooleanValue("success")) {
            throw new RuntimeException("任务提交失败：" + response);
        }

        String promptId = response.getString("prompt_id");

        if (promptId == null || promptId.isEmpty()) {
            throw new RuntimeException("未获取到任务ID");
        }

        System.out.println("任务提交成功：" + promptId);

        // 4. 自动轮询
        for (int i = 0; i < MAX_POLL_COUNT; i++) {

            Thread.sleep(POLL_INTERVAL);

            String resultBody = restTemplate.getForObject(
                    BASE_URL + "/api/workflow/result?prompt_id={id}",
                    String.class,
                    promptId
            );

            JSONObject result = JSONObject.parseObject(resultBody);

            if (result == null || !result.getBooleanValue("success")) {
                throw new RuntimeException("任务查询失败：" + result);
            }

            long elapsed = (System.currentTimeMillis() - startTime) / 1000;

            if (result.getBooleanValue("pending")) {
                System.out.println("视频生成中，已耗时：" + elapsed + "秒");
                continue;
            }

            // 5. 获取视频结果
            JSONArray results = result.getJSONArray("results");

            if (results == null || results.isEmpty()) {
                throw new RuntimeException("未获取到视频结果：" + result);
            }

            String videoUrl = null;

            for (int j = 0; j < results.size(); j++) {
                JSONObject item = results.getJSONObject(j);

                if ("video".equals(item.getString("type"))) {
                    videoUrl = item.getString("url");
                    break;
                }
            }

            if (videoUrl == null || videoUrl.isEmpty()) {
                throw new RuntimeException("未获取到视频地址");
            }

            if (!videoUrl.startsWith("http")) {
                videoUrl = BASE_URL + videoUrl;
            }

            System.out.println("视频生成成功：" + videoUrl);
            System.out.println("生成耗时：" + elapsed + "秒");

            // 6. 下载视频
            byte[] videoBytes = restTemplate.getForObject(
                    videoUrl,
                    byte[].class
            );

            if (videoBytes == null || videoBytes.length == 0) {
                throw new RuntimeException("视频下载失败");
            }

            Files.write(Paths.get(OUTPUT_PATH), videoBytes);

            // 7. 输出结果
            long totalTime =
                    (System.currentTimeMillis() - startTime) / 1000;

            System.out.println("================================");
            System.out.println("视频下载成功");
            System.out.println("保存路径：" + Paths.get(OUTPUT_PATH).toAbsolutePath());
            System.out.println("文件大小：" + videoBytes.length / 1024 + " KB");
            System.out.println("总耗时：" + totalTime + "秒");
            System.out.println("================================");

            return;
        }

        throw new RuntimeException("轮询超时，任务ID：" + promptId);
    }
}