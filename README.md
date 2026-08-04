# livetalking-lab

用 [LiveTalking](https://github.com/lipku/LiveTalking)（wav2lip256 / MuseTalk）探索低延迟实时数字人方案，作为 [cyberGirl](../cyberGirl) 项目里 Ditto 扩散模型数字人的对比 / 替代候选。

## 背景

cyberGirl 现有的 Ditto 数字人方案（扩散模型逐段生成）实测端到端延迟里，Ditto 生成阶段占了约 66%——这是架构性瓶颈，扩散采样本身就慢，调不动。LiveTalking 走的是另一条路：GAN 逐帧口型驱动，生成开销接近零，代价是画质通常更糊一些（但实测下来这个画质差距在正常光线/半身构图下其实不算明显）。

## 架构

**不重装一遍语音管线**：cyberGirl 现有的语音管线（VAD/STT/LLM/声音克隆）保持不动，只是通过一个薄桥接服务把它接到 LiveTalking 上：

```
cyberGirl 语音管线(VAD/STT/LLM/TTS声音克隆, 不改代码)
        │  POST 裸 PCM16 16kHz 音频 (DITTO_AVATAR_URL)
        ▼
bridge/server.py  (转发, 补 sessionid, 包 WAV)
        │  POST /humanaudio
        ▼
LiveTalking (wav2lip256 / MuseTalk, WebRTC 输出)
        │
        ▼
浏览器 (index.html, 点"开始连接")
```

`speech-to-speech/TTS/qwen3_tts_handler.py` 的 `_send_to_avatar()` 本来就是一个跟 Ditto 无关的干净 HTTP 契约——POST 音频到 `DITTO_AVATAR_URL`。桥接服务实现同样的契约，cyberGirl 那边只需要改一个环境变量 + 重启一次管线，就能在 Ditto 和 LiveTalking 两套数字人后端之间切换对比，用的是同一个角色人格、同一份声音克隆。

## 目录结构

```
livetalking-lab/
├── LiveTalking/        # clone 官方仓库(不进这个仓库, 见 .gitignore), 独立 venv
├── bridge/server.py    # Ditto契约 -> LiveTalking /humanaudio 的桥接服务
├── comparisons/         # 录制的画质对比视频(本地看, 不进仓库)
├── config.env           # 切模型/端口等配置
├── start.sh / stop.sh    # 一键启停
└── docs/进度.md          # 详细过程记录: 踩过的坑、验证方式、待办
```

## 快速开始

```bash
bash start.sh                    # 按 config.env 的 LT_MODEL(默认 wav2lip)启动
bash start.sh --model musetalk   # 命令行临时切模型
bash stop.sh                     # 停干净
```

启动完之后：
1. 浏览器打开 `http://127.0.0.1:8010/index.html`，点"开始连接"
2. cyberGirl 那边设置 `DITTO_AVATAR_URL=http://127.0.0.1:9000/generate`，重启一次 `s2s_pipeline.py`
3. 正常对话，回复会驱动 LiveTalking 里的形象说话

## 已验证 / 已知情况

- RTX 5090 (Blackwell/sm_120)：torch 2.9.1+cu128 无兼容问题，wav2lip256 与 MuseTalk 都能稳定跑到 25fps 实时
- 桥接链路：用 cyberGirl 真实的 TTS 组件（真实声音克隆）做过完整端到端验证
- 形象照片分辨率**必须是偶数宽高**（h264/WebRTC 编码器的硬性要求），否则会让整个服务卡死——已在本地 patch 里自动裁剪修复，细节见 `docs/进度.md`
- LiveTalking 自带的服务端录制功能（`/record`）原版有 bug（`self.width`/`self.height` 从未被赋值），已本地修复
- 画质对比：wav2lip256（显存~1.6G）vs MuseTalk（显存~22G），实测肉眼差距没有想象中大，具体看 `comparisons/` 里的视频

详细的踩坑记录、验证方法、待办事项见 [`docs/进度.md`](docs/进度.md)。
