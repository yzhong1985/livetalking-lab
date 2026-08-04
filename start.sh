#!/usr/bin/env bash
# ========================================================================
# 一键启动 LiveTalking + 桥接服务, 配置文件切换 wav2lip/musetalk
#   bash start.sh                  按 config.env
#   bash start.sh --model musetalk 命令行临时覆盖模型(不改配置文件)
#
# 启动完之后:
#   1. 浏览器打开 http://127.0.0.1:${LT_PORT}/index.html, 点"开始连接"
#   2. cyberGirl 那边设置 DITTO_AVATAR_URL=http://127.0.0.1:${BRIDGE_PORT}/generate,
#      重启一次 s2s_pipeline.py, 就能对着 LiveTalking 形象说话
# ========================================================================
set -e
ROOT=/mnt/e/Projects/livetalking-lab
log() { echo "[$(date +%H:%M:%S)] $*"; }

# ---- 命令行参数(优先级高于 config.env) ----
MODEL_CLI=""
while [ $# -gt 0 ]; do
  case "$1" in
    --model) MODEL_CLI="$2"; shift 2 ;;
    *) echo "未知参数: $1 (可用: --model wav2lip|musetalk)"; exit 1 ;;
  esac
done

# ---- 读配置(config.env), 缺项用默认值兜底 ----
[ -f "$ROOT/config.env" ] && source "$ROOT/config.env"
: "${LT_MODEL:=wav2lip}"
: "${LT_AVATAR_WAV2LIP:=wav2lip256_avatar1}"
: "${LT_AVATAR_MUSETALK:=musetalk_avatar1}"
: "${LT_PORT:=8010}"
: "${BRIDGE_PORT:=9000}"
: "${STUN_SERVER:=stun:stun.l.google.com:19302}"

MODEL="${MODEL_CLI:-$LT_MODEL}"
if [ "$MODEL" = "wav2lip" ]; then
  AVATAR_ID="$LT_AVATAR_WAV2LIP"
elif [ "$MODEL" = "musetalk" ]; then
  AVATAR_ID="$LT_AVATAR_MUSETALK"
else
  echo "LT_MODEL/--model 只能是 wav2lip 或 musetalk, 收到: $MODEL"
  exit 1
fi

# 本机服务健康检查/桥接服务出站请求都要绕开系统代理(Windows Clash/VPN 会劫持 127.0.0.1,
# 导致 curl/urllib 挂起或超时, 详见 docs/进度.md 的踩坑记录)
export no_proxy="127.0.0.1,localhost,::1"
export NO_PROXY="$no_proxy"

# ---- 1) LiveTalking 服务 ----
if curl -s --max-time 3 "http://127.0.0.1:${LT_PORT}/index.html" -o /dev/null 2>/dev/null; then
  log "✓ LiveTalking 已在运行(模型/形象沿用上次启动; 想切模型需先 bash stop.sh)"
else
  log "→ 启动 LiveTalking(model=$MODEL, avatar=$AVATAR_ID)..."
  ( cd "$ROOT/LiveTalking" \
    && source .venv-lt/bin/activate \
    && nohup python app.py --transport webrtc --model "$MODEL" --avatar_id "$AVATAR_ID" \
       --stun "$STUN_SERVER" --listenport "$LT_PORT" \
       > "$ROOT/_livetalking.log" 2>&1 & )
  echo -n "  等待服务就绪(wav2lip约20s, musetalk约30s) "
  for i in $(seq 1 60); do
    curl -s --max-time 3 "http://127.0.0.1:${LT_PORT}/index.html" -o /dev/null 2>/dev/null && { echo " ✓ [$(date +%H:%M:%S)]"; break; }
    echo -n "."; sleep 2
  done
fi

# ---- 2) 桥接服务(cyberGirl语音管线 -> LiveTalking) ----
if curl -s --max-time 3 "http://127.0.0.1:${BRIDGE_PORT}/" -o /dev/null 2>/dev/null; then
  log "✓ 桥接服务已在运行"
else
  log "→ 启动桥接服务(端口 ${BRIDGE_PORT})..."
  nohup python3 "$ROOT/bridge/server.py" --port "$BRIDGE_PORT" --lt-url "http://127.0.0.1:${LT_PORT}" \
    > "$ROOT/_bridge.log" 2>&1 &
  sleep 1
fi

echo
log "完成。接下来:"
echo "  1) 浏览器打开 http://127.0.0.1:${LT_PORT}/index.html, 点『开始连接』"
echo "  2) cyberGirl 那边: DITTO_AVATAR_URL=http://127.0.0.1:${BRIDGE_PORT}/generate 重启一次 s2s_pipeline.py"
echo "  3) 测完想切回 Ditto: DITTO_AVATAR_URL=http://127.0.0.1:8902/generate 重启管线"
echo "  4) 想切模型(wav2lip<->musetalk): bash stop.sh && bash start.sh --model musetalk (或改 config.env)"
