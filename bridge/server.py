"""
bridge/server.py — Ditto avatar_service.py 契约 -> LiveTalking /humanaudio 桥接服务

cyberGirl 的 speech-to-speech/TTS/qwen3_tts_handler.py 的 _send_to_avatar() 把裸
PCM16 16kHz 音频 POST 到 DITTO_AVATAR_URL(形如 http://host:port/generate)，阻塞
等响应即可(Ditto 那边是"生成完才返回"；LiveTalking 是实时流式渲染，/humanaudio
提交即返回，真实播放时长由 qwen3_tts_handler.py 自己 time.sleep(dur) 兜底，这里
不用额外模拟阻塞)。

这里把同样的请求原样转发给 LiveTalking 的 POST /humanaudio(multipart/form-data,
需要 sessionid + wav 文件)。sessionid 从 LiveTalking 的 GET /api/admin/sessions
现查——本地单人测试场景下取最新的一个。

用法:
    python server.py [--port 9000] [--lt-url http://127.0.0.1:8010]

cyberGirl 那边把 DITTO_AVATAR_URL 环境变量指到
    http://127.0.0.1:9000/generate
重启一次语音管线，就能让同一套人格+声音克隆对着 LiveTalking 形象说话。

不支持的部分(不影响主对话流程，qwen3_tts_handler.py 里这些调用本来就有
try/except 兜底，失败只是打个"不致命"警告):
    - /switch_avatar (角色切形象照片)
    - /reset_fillers /generate_filler /play_filler (过渡语视频池)
"""
import argparse
import io
import json
import logging
import urllib.error
import urllib.request
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [bridge] %(message)s")
logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000


def pcm16_to_wav_bytes(pcm: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def build_multipart(fields: dict, file_field: str, filename: str, file_bytes: bytes,
                     content_type: str = "audio/wav"):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    parts.append(
        (f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
         f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n').encode()
        + file_bytes + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
               "Content-Length": str(len(body))}
    return body, headers


class Bridge:
    def __init__(self, lt_url: str):
        self.lt_url = lt_url.rstrip("/")

    def get_latest_session(self):
        try:
            with urllib.request.urlopen(f"{self.lt_url}/api/admin/sessions", timeout=5) as resp:
                data = json.loads(resp.read())
            sessions = data.get("data", {}).get("sessions", [])
            if not sessions:
                return None
            return sessions[-1]["sessionid"]
        except Exception as e:
            logger.warning(f"查询 LiveTalking 活跃会话失败: {e}")
            return None

    def send_audio(self, pcm: bytes):
        sessionid = self.get_latest_session()
        if sessionid is None:
            raise RuntimeError(
                "没有活跃的 LiveTalking WebRTC 会话 —— 浏览器打开 "
                f"{self.lt_url}/index.html 点『开始连接』了吗?"
            )
        wav_bytes = pcm16_to_wav_bytes(pcm)
        body, headers = build_multipart({"sessionid": sessionid}, "file", "audio.wav", wav_bytes)
        req = urllib.request.Request(f"{self.lt_url}/humanaudio", data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
        if result.get("code", 0) != 0:
            raise RuntimeError(f"LiveTalking /humanaudio 返回错误: {result}")
        logger.info(f"[session {sessionid}] 音频已提交, {len(pcm) / 2 / SAMPLE_RATE:.2f}s")


def make_handler(bridge: Bridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            if path != "/generate":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", 0))
            pcm = self.rfile.read(length)
            try:
                bridge.send_audio(pcm)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                logger.error(f"转发音频失败: {e}")
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode())

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--lt-url", default="http://127.0.0.1:8010")
    args = ap.parse_args()

    bridge = Bridge(args.lt_url)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(bridge))
    logger.info(f"桥接服务启动: http://127.0.0.1:{args.port}/generate -> {args.lt_url}/humanaudio")
    logger.info(f"cyberGirl 那边设置 DITTO_AVATAR_URL=http://127.0.0.1:{args.port}/generate 后重启语音管线即可切换后端")
    srv.serve_forever()


if __name__ == "__main__":
    main()
