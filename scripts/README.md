# 상태줄 저장기 (Claude 사용량)

대시보드의 Claude 한도 %·초기화 시각은 Claude Code 상태줄이 저장하는 `~/.claude/dashboard-usage.json`에서 읽습니다.
이 폴더의 파일은 홈 폴더 설치본의 사본입니다. 고치면 `~/.claude/` 쪽도 같이 바꿔 주세요.

- `statusline-dashboard.py` → `~/.claude/statusline-dashboard.py` : 여러 세션이 동시에 써도 창(5시간/주간)별로 병합해 저장하고, `~/.claude/dashboard-usage.log`에 최근 300줄을 남깁니다.
- `statusline-wrapper.sh` → `~/.claude/statusline-wrapper.sh` : 같은 입력을 저장기와 claude-hud에 모두 넘깁니다. `settings.json`의 `statusLine.command`는 이 파일을 가리켜야 합니다.
- 서버(`backend/usage.py`의 `statusline_watchdog`)가 1분마다 `statusLine`이 위 파일을 거치는지 보고, 바뀌었으면 그 키 하나만 되돌립니다(백업 `settings.json.bak.<시각>` 생성).
