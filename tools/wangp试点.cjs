const { chromium } = require('playwright');
const fs = require('node:fs/promises');
const path = require('node:path');
const { execFile } = require('node:child_process');
const { promisify } = require('node:util');

const execute = promisify(execFile);

async function verify(output) {
    const media = path.join(output, '媒体.mp4');
    const { stdout } = await execute('ffprobe', [
        '-v', 'error', '-select_streams', 'v:0', '-show_streams', '-show_format', '-of', 'json', media,
    ]);
    const { streams: [stream], format } = JSON.parse(stdout);
    if (!stream || !(Number(format.duration) > 0)) throw new Error('缺少可用视频流或时长');
    const { stderr } = await execute('ffmpeg', [
        '-hide_banner', '-xerror', '-i', media, '-map', '0:v:0',
        '-vf', 'blackdetect=d=0.2,freezedetect=n=-50dB:d=0.6,scdet=t=15', '-f', 'null', '-',
    ]);
    const flags = stderr.split('\n').filter(line => /black_start|freeze_start|freeze_end|lavfi.scd.time/.test(line));
    const duration = Number(format.duration);
    for (const [index, ratio] of [0, 0.25, 0.5, 0.75, 0.95].entries()) {
        await execute('ffmpeg', [
            '-hide_banner', '-loglevel', 'error', '-y', '-ss', (duration * ratio).toFixed(3),
            '-i', media, '-frames:v', '1', path.join(output, `关键帧-${index + 1}.png`),
        ]);
    }
    await execute('ffmpeg', [
        '-hide_banner', '-loglevel', 'error', '-y', '-sseof', '-0.3', '-i', media,
        '-map', '0:v:0', '-update', '1', path.join(output, '实际尾帧.png'),
    ]);
    let applied;
    if (format.tags?.comment) {
        try {
            const settings = JSON.parse(format.tags.comment);
            const {
                model_type, video_length, resolution, seed, num_inference_steps, generation_time,
            } = settings;
            applied = { model_type, video_length, resolution, seed, num_inference_steps, generation_time };
        } catch {
            // 普通 MP4 可能没有 WanGP 生成参数。
        }
    }
    const report = {
        applied, duration, width: stream.width, height: stream.height,
        frames: stream.nb_frames, fps: stream.avg_frame_rate, flags,
    };
    await fs.writeFile(path.join(output, '媒体检查.json'), JSON.stringify(report, null, 2) + '\n');
    console.log(report);
}

async function run() {
    const [address, image, promptFile, output, tuningFile] = process.argv.slice(2);
    if (address === '--verify' && image) return verify(image);
    if (!address || !image || !promptFile || !output) {
        throw new Error('用法：node tools/wangp试点.cjs <地址> <首帧> <提示词文件> <本次输出目录> [参数JSON]');
    }
    const origin = new URL(address).origin;
    const prompt = (await fs.readFile(promptFile, 'utf8')).trim().replace(/\s*\n+\s*/g, ' ');
    if (!prompt) throw new Error('提示词为空');
    const tuning = tuningFile ? JSON.parse(await fs.readFile(tuningFile, 'utf8')) : {};
    const { frames = 121, seed = 202601, model = 'Default', resolutionBudget = '320x320', resolutionCategory } = tuning;
    const steps = tuning.steps ?? (model === 'FastWan' ? null : 30);
    if (!['Default', 'FastWan'].includes(model)) throw new Error('未知模型选项');
    for (const [name, value] of Object.entries({ frames, seed, steps })) {
        if (value !== null && (!Number.isSafeInteger(value) || value < 0)) throw new Error(`无效参数：${name}`);
    }
    if (!/^\d+x\d+$/.test(resolutionBudget)) throw new Error('分辨率预算须为宽x高');
    await fs.access(image);
    await fs.mkdir(path.dirname(output), { recursive: true });
    await fs.mkdir(output);
    const request = { image, prompt, frames, seed, model, resolutionBudget, resolutionCategory, steps };
    const journal = async (state, extra = {}) => {
        const record = JSON.stringify({ ...request, state, ...extra }, null, 2);
        await fs.writeFile(path.join(output, '请求.json.tmp'), record);
        await fs.rename(path.join(output, '请求.json.tmp'), path.join(output, '请求.json'));
    };
    await journal('准备');
    const browser = await chromium.launch({ channel: 'chrome' });
    let submitted = false;
    try {
        const page = await browser.newPage();
        await page.goto(origin, { waitUntil: 'domcontentloaded' });
        const variant = page.locator('#model_list input:visible');
        if ((await variant.inputValue()).trim() !== model) {
            await variant.click();
            const option = page.getByRole('option', { name: new RegExp(`\\b${model}\\b`) });
            if (await option.getAttribute('data-wangp-availability') !== 'available') {
                throw new Error(`当前模型不可用：${model}`);
            }
            await option.dispatchEvent('mousedown');
            await option.dispatchEvent('click', {}, { timeout: 1000 }).catch(() => {});
        }
        if (model === 'FastWan') {
            await page.getByText(/FastWan2\.2-TI2V-5B-Full-Diffusers/).first().waitFor({ state: 'visible' });
        }
        if ((await variant.inputValue()).trim() !== model) throw new Error('页面未切换到目标模型');
        await page.getByRole('radio', { name: 'Start with Image', exact: true }).check();
        const upload = page.locator('#component-88 input[type=file]');
        if (await upload.count() === 0) {
            await page.locator('button#component-94').click();
        }
        await upload.setInputFiles(image);
        await page.locator('#component-88 img').first().waitFor({ state: 'visible' });
        await page.locator('#wangp-prompt-advanced textarea:visible').fill(prompt);
        await page.getByRole('spinbutton', { name: /number input for Number of frames/ }).fill(String(request.frames));
        await page.getByRole('spinbutton', { name: /number input for Seed/ }).fill(String(request.seed));
        const stepInput = page.getByRole('spinbutton', { name: /number input for Number of Inference Steps/ });
        if (request.steps !== null) await stepInput.fill(String(request.steps));
        await stepInput.press('Tab');
        request.steps = Number(await stepInput.inputValue());
        if (resolutionCategory) {
            const category = page.getByRole('listbox', { name: 'Category', exact: true });
            if (await category.inputValue() !== resolutionCategory) {
                await category.click();
                await page.getByRole('option', { name: resolutionCategory, exact: true }).dispatchEvent('mousedown');
                if (await category.inputValue() !== resolutionCategory) throw new Error('页面未应用分辨率分类');
            }
        }
        const budget = page.locator('#wangp-resolution input:visible');
        if (!(await budget.inputValue()).startsWith(request.resolutionBudget)) {
            await budget.click();
            const choice = page.getByRole('option', { name: new RegExp(`^${request.resolutionBudget}(?: |$)`) });
            await choice.dispatchEvent('mousedown');
            if (!(await budget.inputValue()).startsWith(request.resolutionBudget)) {
                throw new Error('页面未应用分辨率预算');
            }
        }
        const sources = 'video[src], video source[src], a[href*=".mp4"]';
        const existing = await page.locator(sources).evaluateAll(nodes => nodes.map(node => node.src || node.href));
        const eventIds = new Set();
        page.on('response', async response => {
            if (new URL(response.url()).pathname.endsWith('/queue/join')) {
                const result = await response.json().catch(() => ({}));
                if (result.event_id) eventIds.add(result.event_id);
            }
        });
        await journal('准备提交');
        submitted = true;
        await page.getByRole('button', { name: 'Generate', exact: true }).click();
        const queueEntry = page.getByText(/New Video,.*frames.*inference steps/).first();
        await queueEntry.waitFor({ state: 'visible', timeout: 60_000 });
        await journal('队列已受理，等待结果', { eventIds: [...eventIds], queueEntry: await queueEntry.innerText() });
        console.log('已点击生成，等待 WanGP 输出');
        const media = await page.waitForFunction(({ sources, existing, origin }) => {
            for (const node of document.querySelectorAll(sources)) {
                const source = node.src || node.href;
                if (!source) continue;
                const url = new URL(source, origin);
                if (url.origin === origin && /\.mp4($|\?)/i.test(url.href) && !existing.includes(url.href)) {
                    return url.href;
                }
            }
        }, { sources, existing, origin }, { timeout: 1_800_000 });
        const url = await media.jsonValue();
        await journal('已获得媒体地址', { url, eventIds: [...eventIds] });
        let data;
        for (let attempt = 1; attempt <= 3; attempt++) {
            try {
                const response = await page.request.get(url, { timeout: 120_000 });
                if (!response.ok()) throw new Error(`下载失败，HTTP ${response.status()}`);
                data = await response.body();
                if (data.subarray(4, 8).toString() !== 'ftyp') throw new Error('下载内容缺少 MP4 文件头');
                break;
            } catch (error) {
                if (attempt === 3) throw error;
                await new Promise(resolve => setTimeout(resolve, attempt * 2000));
            }
        }
        await fs.writeFile(path.join(output, '媒体.mp4'), data);
        await journal('已下载，待验收', { url, eventIds: [...eventIds], bytes: data.length });
        await verify(output);
    } catch (error) {
        const page = browser.contexts()[0]?.pages()[0];
        if (page) await page.screenshot({ path: path.join(output, '现场.png') }).catch(() => {});
        if (!(await fs.readFile(path.join(output, '请求.json'), 'utf8')).includes('"url"')) {
            const recorded = JSON.parse(await fs.readFile(path.join(output, '请求.json'), 'utf8'));
            await journal(submitted ? '已尝试提交，须先核对队列' : '提交前失败', {
                eventIds: recorded.eventIds, queueEntry: recorded.queueEntry, error: String(error),
            });
        }
        throw error;
    } finally {
        await browser.close();
    }
}

run().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
