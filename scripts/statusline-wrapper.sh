#!/usr/bin/env bash
# 상태줄 래퍼: Claude Code 가 주는 세션 JSON 을 (1) 대시보드용 사용량 저장기와 (2) claude-hud 에 모두 넘깁니다.
# 어느 한쪽이 실패하거나 멈춰도 다른 쪽에 영향이 없게 각각 시간 제한을 둡니다 (저장기가 먼저).
input=$(cat)
printf '%s' "$input" | timeout 3 python3 "$HOME/.claude/statusline-dashboard.py" >/dev/null 2>&1 || true
printf '%s' "$input" | timeout 5 "$HOME/.local/share/node-v24.22.3-linux-x64/bin/node" "$HOME/.claude/plugins/claude-hud/statusline.mjs" || true
