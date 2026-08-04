#!/usr/bin/env bash
# ========================================================================
# 一键停止：LiveTalking 服务 + 桥接服务
# 用法：bash stop.sh
# ========================================================================
echo "== 停止 livetalking-lab =="

if pkill -9 -f 'app.py --transport webrtc' 2>/dev/null; then
  echo "  ✓ LiveTalking 已停"
else
  echo "  · LiveTalking 未在运行"
fi

if pkill -9 -f 'bridge/server[.]py' 2>/dev/null; then
  echo "  ✓ 桥接服务已停"
else
  echo "  · 桥接服务未在运行"
fi

echo "完成"
