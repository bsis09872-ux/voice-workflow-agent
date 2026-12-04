# 결정 기록 (Decision Log)

> 무엇을, 왜 그렇게 정했는지 남깁니다. 발표 Q&A 대비용. 새 결정은 아래에 추가하세요.
>
> **원칙: 발제 기준의 최소한의 틀(노드 5개 흐름, 분기 조건, AsyncPostgresSaver, FastAPI 엔드포인트, 콘솔 발송)은 반드시 지킨다. 발제와 다르게 바꾸는 것은 튜터님과 상의한 뒤에만 반영하고, 아래 표에 '튜터 확인' 여부를 남긴다.**

| 날짜 | 결정 | 이유 | 상태 |
| --- | --- | --- | --- |
| 12/3 | 레포 이름 `voice-workflow-agent` | 메일 외 워크플로우(일정 등)로 확장 가능하게 범용 이름 | 확정 |
| 12/3 | 폴더 구조: 실습1과 같은 `src/` 계층형 (domain / application / infrastructure / presentation / wiring) | 수업 구조 적용, Port/Adapter로 구현체 교체 쉬움 | 확정 |
| 12/3 | 실행: `uvicorn main:app --app-dir src`, import는 `from shared...` | 실습과 동일 | 확정 |
| 12/3 | 기능 모듈 이름 `mail/` (`email/` 금지) | 표준 라이브러리 `email`과 충돌 → `smtplib` 깨짐 | 확정 |
| 12/3 | 역할별 모델 분리: 음성 분석 = Gemini, 검수·보완 = GPT-6 Luna | Luna는 음성 미지원 / 검수 루프 호출을 Luna로 돌려 Gemini 무료 한도 절약 | 확정 |
| 12/3 | API 키는 시스템 환경변수 (`GOOGLE_API_KEY`, `OPENAI_API_KEY`), 코드에서 넘기지 않음 | 각 패키지가 자동으로 읽음, `.env` 유출 위험 감소 | 확정 |
| 12/4 | 음성 모델 = `gemini-3.5-flash-lite`, 텍스트 모델 = `gpt-6-luna` | 기본 제공 Luna는 음성 미지원 → 튜터 가이드로 음성만 Gemini 3.5 Flash-Lite. 처음 "flash"로 잘못 들어 생긴 혼선 정리 (발제문 Step 2의 "3.6 flash" 문구와 무관하게 확정) | 확정 |
| 12/4 | 사람 승인(HITL) 포함, 검토 링크 방식(튜터 방식) | 수업 확장 + 리뷰 권장. 3장 3·4강, 실습1 `interrupt()` + `Command(resume)` 패턴 | 확정 |
| 12/4 | 발제 분기 조건(4점 이상 또는 2회 보완)은 유지, 이동 대상만 send_email → human_review | 발제 규칙 보존 + 발송 전 사람 확인. 12/4 리뷰에서 튜터님이 HITL 포함을 허용했지만, 발제 흐름이 바뀌는 부분이므로 **이 구체적인 연결 방식은 튜터님께 한 번 더 확인** | 튜터 확인 필요 |
| 12/4 | 체크포인터: `AsyncPostgresSaver` (Docker Postgres) | MemorySaver는 재시작 시 소멸, 비동기로 병목 방지 (리뷰) | 확정 |
| 12/4 | 발송: 기본 `SEND_MODE=console` (발제 기준), SMTP/MCP는 선택 확장 | 발제는 콘솔 로깅 | 확정 |
| 12/4 | 주소록에 없는 주소는 자동 등록하지 않고, 사람이 확정 + 발송 성공 후 등록 | 수업 안내 "이메일 주소 확인" 보안 설계 | 확정 |
| 12/4 | Time Travel 롤백 제외, 서브그래프·콜백 우선 | 리뷰 메모 | 확정 |
| 12/4 | 화면: **Jinja2** | 발제 기술 스택 명시, FastAPI 서버 하나로 화면까지, 튜터식 검토 링크(`GET /review/{thread_id}`)가 자연스러움. 녹음용 JS(MediaRecorder)만 예외 | 확정 |
| 12/4 | REVISE 시 `iteration_count` **초기화하지 않음** (A안) | 세 가지 안을 비교함 — A: 초기화 안 함(REVISE 한 번에 AI는 한 번만 고치고 바로 사람에게 다시 보여 줌) / B: 0으로 초기화(REVISE 후 AI가 다시 최대 2회 자가 보완) / C: `iteration_count`는 초기화하고 사람의 REVISE 횟수를 따로 세어 상한 두기. 사람이 직접 지시했으니 그 지시만 반영해 바로 확인하는 게 자연스럽고, 모델 호출·대기 시간이 적어 무료 한도와 라이브 시연에 유리해서 A 선택. 품질이 아쉬우면 사람이 REVISE를 다시 누르면 됨. 발제에 없는 확장 기능이라 발제 틀과 충돌 없음 | 확정 |
| 12/4 | 테스트 데이터: 가상 인물 + `@example.com` 주소 + Windows 내장 TTS로 샘플 음성 생성 | 무료 티어 입력 데이터가 Google 제품 개선에 쓰일 수 있음, 목소리도 개인정보. example.com은 예약 도메인이라 오발송 위험 없음 | 확정 |
