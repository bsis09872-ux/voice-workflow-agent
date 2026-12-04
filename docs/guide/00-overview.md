# 00. 전체 지도 — voice-workflow-agent

> 이 가이드는 **정답 코드집이 아니라 길잡이**입니다. 직접 구현하고, 막힐 때만 힌트를 단계별로 펼쳐 보세요.
>
> 📌 **원칙:** 발제 기준의 최소한의 틀(노드 5개 흐름, 분기 조건, AsyncPostgresSaver, FastAPI 엔드포인트, 콘솔 발송)은 반드시 지킵니다. 발제와 다르게 바꾸는 것은 **튜터님과 상의한 뒤에만** 반영하고 `docs/decisions.md`에 기록합니다.

## 0-1. 힌트 사용법

모든 작업(Task)에는 힌트가 3단계로 있습니다. **1 → 2 → 3 순서로만** 펼치세요.

| 단계 | 내용 | 언제 펼치나 |
| --- | --- | --- |
| 💡 Hint 1 | 생각할 질문, 검색 키워드, 참고 교안 위치 | 무엇을 해야 할지 감이 안 올 때 |
| 🧩 Hint 2 | 함수·클래스 뼈대 (이름, 인자, 반환 타입) | 방향은 알겠는데 모양이 안 잡힐 때 |
| ✅ Hint 3 | 예시 코드 | 10분 이상 막혔을 때. **보고 나서 덮고 다시 직접 쳐 보기** |

Hint 3은 "한 가지 정답 예시"일 뿐입니다. 이름이나 구조는 자유롭게 바꿔도 됩니다.

---

## 0-2. 발제 조건 (기준)

**과제명:** 음성 비즈니스 메일 자동화 에이전트 구축
**핵심:** 음성 메모 → 수신자·용건·기한 추출 → 주소록 동기화 → 품질 자가 검수(Self-Correction) 루프 → 발송

| # | 발제 구현 목표 | 이 프로젝트에서 |
| --- | --- | --- |
| 1 | 멀티모달 챗 모델(`init_chat_model`)의 오디오 입력 처리 | Gemini 3.5 Flash-Lite (OpenAI Luna는 음성 미지원) + 텍스트 노드는 GPT-6 Luna |
| 2 | 정형 데이터 추출 → State 누적, 주소록 자동 갱신 | `with_structured_output` + 주소록 Port/Adapter |
| 3 | 조건부 엣지로 품질 평가 + 재생성 루프 | 4점 이상 통과 / 최대 2회 보완 |
| 4 | `AsyncPostgresSaver` 비동기 상태 저장 + FastAPI REST | 실습1(스마트 여행 플래너) 구조 그대로 |

> ✅ **모델 확정 (12/4):** 음성 분석 = **`gemini-3.5-flash-lite`**, 검수·보완 = **`gpt-6-luna`**
> - 기본 제공 모델 GPT-6 Luna는 음성 입력을 지원하지 않아, 튜터님 가이드로 음성만 Gemini 3.5 Flash-Lite 사용
> - 처음에 "flash"로 잘못 들어 생긴 혼선이며, 발제문 Step 2의 "gemini 3.6 flash" 문구와 무관하게 위 조합으로 확정
> - 코드는 `.env`의 `AUDIO_MODEL` / `TEXT_MODEL`로 관리 (01-setup Task 1-2, 1-4)

> ⚠️ **발제 분기 조건과의 차이:** 발제는 `quality_score >= 4` 또는 `iteration_count >= 2`이면 **send_email로 바로 이동**합니다. 이 프로젝트는 그 조건은 그대로 유지하되, 이동하는 곳을 **human_review(사람 승인) → send_email**로 바꿨습니다. 즉 "2회 보완 후에도 품질 미달이면 그래도 다음 단계로 간다"는 발제 규칙은 같고, 발송 전에 사람이 한 번 더 확인합니다. 발표 때 이 차이를 명시하세요.
> 🟡 **튜터 확인 필요:** 12/4 리뷰에서 HITL 포함은 허용됐지만, 발제 흐름이 바뀌는 부분이라 이 연결 방식(검수 통과 → human_review → send_email)은 구현 전에 한 번 더 확인하세요.

**확장 (수업 안내 + 12/4 리뷰)**

| 확장 | 채택 | 근거 교안 |
| --- | --- | --- |
| 사람 승인 HITL (검토 링크 → 수정 → 승인) | ✅ 필수로 격상 | 3장 3강, 3장 4강, 실습1 `human_approval_node` |
| 녹음 버튼 (누르면 녹음, 다시 누르면 전송) | ✅ | — |
| 이메일 주소 확인 · 개인정보 보호 | ✅ | — |
| 서브그래프 · 콜백으로 효율화 | ✅ (기본 흐름 완성 후) | 2장 6강, 3장 6강 |
| MCP (프롬프트 관리 / 발송 도구) | ✅ (주말) | 실습 공통 FastMCP |
| Langfuse 관제 | 선택 (주말, 여유 시) | 5장 1강 |
| Time Travel 롤백 | ✕ (리뷰: 롤백보다 서브그래프·콜백이 중요) | 3장 5강 |
| 멀티 에이전트 (Supervisor·Hierarchical) | ✕ (이번 범위 밖, 발표 때 "확장 방향"으로 언급만) | 4장 |

---

## 0-3. 최종 워크플로우

```txt
[START]
   │
   ▼
[process_audio]   Gemini Flash-Lite: 음성 → 전사 + 수신자/제목/본문/기한 (구조화 출력)
   │
   ▼
[sync_contacts]   주소록 조회 → recipient_email, email_verified
   │
   ▼
┌─►[critique_draft]  GPT-6 Luna: 격식·명확성·기한 1~5점 + 피드백
│      │
│      ├─ score ≤ 3 이고 iteration < 2 ──► [refine_draft] ──┐
│      │                                                   │
│      ▼ score ≥ 4 또는 iteration ≥ 2                       │
│  [human_review]  interrupt(): 검토 링크에서 대기  ◄─────────┘ (refine 후 다시 critique)
│      │
│      ├─ REVISE (코멘트와 함께 AI 재작성 요청) ──► [refine_draft] ─┘
│      ├─ REJECT ──► [END] (status = REJECTED)
│      ▼ APPROVE (사람이 고친 제목/본문/주소 포함 가능)
│  [send_email]    Port(EmailSender)로 발송 → status = SENT
│      │
▼      ▼
[END]  AsyncPostgresSaver에 모든 단계 스냅샷 저장
```

---

## 0-4. 작업 순서 지도 (가장 중요)

파일을 하나씩 "완성"하지 않습니다. **import 되는 쪽을 먼저, 가져다 쓰는 쪽을 나중에** 만들고, 필요할 때 앞 파일로 돌아가서 항목을 추가합니다. 🔁 표시가 "앞 파일로 돌아가기"입니다.

### Phase 1 — 기본 세팅 (`01-setup.md`) · 오늘 오전
| 순서 | 파일 | 할 일 |
| --- | --- | --- |
| 1-1 | `.env`, `.env.example`, `.gitignore`, `.gitattributes` | 설정값 목록 확정 |
| 1-2 | `shared/core/config.py` | Settings 클래스 |
| 1-3 | `shared/core/logger.py` | 실습 코드 그대로 |
| 1-4 | `shared/infra/llm.py` | 역할별 모델 팩토리 |
| 1-5 | `scripts/smoke_llm.py` | ✔ 두 모델 응답 확인 |
| 1-6 | `docker-compose.yml` | Postgres 기동 |
| 1-7 | `shared/infra/database.py` | 커넥션 풀 + AsyncPostgresSaver |
| 1-8 | `shared/core/schemas.py`, `exceptions.py`, `exception_handlers.py` | 실습 코드 그대로 |
| 1-9 | `wiring/__init__.py` → `main.py` | ✔ 서버 기동 + DB 테이블 생성 확인 |

### Phase 2 — 도메인 (`02-domain.md`) · 오늘 오후 초반
| 순서 | 파일 | 할 일 |
| --- | --- | --- |
| 2-1 | `mail/domain/enums.py` | MailStatus, ReviewAction |
| 2-2 | `mail/domain/mail.py` | Contact, EmailDraft, ReviewDecision |
| 2-3 | `mail/domain/state.py` | VoiceMailState |
| 2-4 | `mail/domain/service/contact_repository.py` | Port |
| 2-5 | `mail/domain/service/email_sender.py` | Port |
| 2-6 | `mail/domain/service/workflow_service.py` | Port + 실행 결과 객체 |

### Phase 3 — 노드 (`03-nodes.md`) · 오늘 오후 핵심
| 순서 | 파일 | 할 일 |
| --- | --- | --- |
| 3-1 | `mail/infrastructure/contacts/json_contact_repository.py` + `contacts.json` | Adapter 1 |
| 3-2 | `mail/infrastructure/sender/console_sender.py` | Adapter 2 |
| 3-3 | `shared/infra/audio.py` | ffmpeg 변환 |
| 3-4 | `mail/infrastructure/langgraph/llm_schemas.py` | 구조화 출력 스키마 |
| 3-5 | `mail/infrastructure/langgraph/prompts.py` | 프롬프트 |
| 3-6 | `mail/infrastructure/langgraph/nodes.py` | 노드 6개 (하나 만들 때마다 테스트) |
| 🔁 | `config.py` | 통과 점수, 최대 반복, BASE_URL 추가 |
| 3-7 | `scripts/try_nodes.py` | ✔ 노드 단독 실행 확인 |

### Phase 4 — 그래프 (`04-workflow.md`) · 오늘 저녁
| 순서 | 파일 | 할 일 |
| --- | --- | --- |
| 4-1 | `mail/infrastructure/langgraph/workflow.py` | 라우팅 함수 + StateGraph |
| 4-2 | `scripts/try_graph.py` | ✔ MemorySaver로 interrupt/resume 확인 |
| 4-3 | `mail/infrastructure/langgraph/engine.py` | AsyncPostgresSaver로 실행 |
| 🔁 | `domain/service/workflow_service.py` | 필요한 메서드 보완 |

### Phase 5 — API (`05-api.md`) · 토요일 오전
application/service → presentation(dependencies, schemas, router) → wiring/mail.py → 🔁 main.py

### Phase 6 — 화면: Jinja2 확정 (`06-frontend.md`) · 토요일 오후
### Phase 7 — 확장: MCP, 서브그래프, 콜백, Langfuse, SMTP (`07-extensions.md`) · 일요일
### Phase 8 — 마무리: 보안 점검, README, 시연 리허설 (`08-wrapup.md`) · 일요일 저녁

---

## 0-5. 이걸 만들려면 알아야 하는 것 (교안 매핑)

| 영역 | 개념 | 교안 |
| --- | --- | --- |
| LangGraph 기초 | State(TypedDict), 노드, 엣지, `START`/`END` | 1장 2~4강, 2장 1강 |
| 분기·루프 | `add_conditional_edges`, 순환과 종료 조건 | 1장 5~6강, 2장 2~3강 |
| 상태 누적 | Reducer (`Annotated[list, reducer]`) | 2장 5강 |
| 모듈화 | 서브그래프 | 2장 6강 |
| 영속성 | 체크포인터, `thread_id`, `AsyncPostgresSaver` | 3장 1~2강 |
| 사람 승인 | `interrupt()`, `Command(resume=...)`, `get_state().next` | 3장 3강, 실습1 |
| 상태 수정 | `update_state(values, as_node=...)` | 3장 4강 |
| 진행 표시 | 스트리밍, 콜백 | 3장 6강 |
| 관제 | Langfuse `CallbackHandler` | 5장 1강 |
| LLM 연동 | `init_chat_model`, `with_structured_output`, 멀티모달 메시지 | 실습1 llm.py |
| 서버 | FastAPI lifespan, `Depends` + `dependency_overrides`, `UploadFile`, Jinja2 | 실습1 main/wiring |
| 구조 | Domain/Application/Infrastructure/Presentation, Protocol(Port) | 실습1 전체 |
| 도구 | FastMCP 서버(SSE), `ClientSession` | 실습 공통 FastMCP |
| 기타 | ffmpeg 오디오 변환, 브라우저 녹음(MediaRecorder) | — |

---

## 0-6. 실행 명령 모음

```powershell
# Postgres
docker compose up -d
docker compose ps

# 서버 (프로젝트 루트에서)
uv run uvicorn main:app --app-dir src --reload --port 8000

# 스크립트 (src 안에서 모듈로)
cd src
uv run python -m scripts.smoke_llm
```

---

## 0-7. 코드 컨벤션 · 커밋 컨벤션

### 코드 컨벤션
| 항목 | 규칙 | 예 |
| --- | --- | --- |
| 파일·폴더·함수·변수 | `snake_case` | `json_contact_repository.py`, `get_llm()` |
| 클래스 | `PascalCase` | `MailNodes`, `ConsoleEmailSender` |
| 상수·환경변수 | `UPPER_SNAKE_CASE` | `AUDIO_MODEL`, `CRITIQUE_PASS_SCORE` |
| Enum 값 | 대문자 문자열 (`StrEnum`) | `ReviewAction.APPROVE = "APPROVE"` |
| import | 표준 라이브러리 → 외부 패키지 → 우리 모듈 순, 그룹 사이 빈 줄. `src` 기준 절대 경로 (`from shared...`, `from mail...`) | |
| 계층 의존 | `domain`은 `langgraph`·`fastapi`·`shared.infra`를 import 하지 않음. 구현체 선택은 `wiring`에서만 | |
| 타입 힌트 | 함수 인자·반환값에 항상. `X \| None` 형식 (3.10+) | `async def find_by_name(self, name: str) -> Contact \| None` |
| 비동기 | I/O(LLM, DB, 파일 변환)는 `async def` + `await`. 동기 라이브러리는 `asyncio.to_thread` | |
| 로그 | `print` 대신 `get_logger(__name__)`. 이메일 주소는 마스킹 | |
| 설정 | 값은 코드에 직접 쓰지 않고 `settings`에서. API 키는 시스템 환경변수 | |
| 주석·docstring | 한국어 OK. "무엇을"보다 "왜"를 적기 | |
| 포맷 (선택) | `uv add --dev ruff` → `uv run ruff format src` / `uv run ruff check src` | |

### 커밋 컨벤션
형식: `type: 요약` (요약은 한국어, 50자 안쪽, 마침표 없이). 필요하면 한 줄 띄우고 본문에 "왜" 바꿨는지.

| type | 언제 |
| --- | --- |
| `feat` | 새 기능 |
| `fix` | 버그 수정 |
| `docs` | 문서만 변경 |
| `refactor` | 동작은 같고 구조만 변경 (예: 서브그래프 분리) |
| `chore` | 설정·의존성·폴더 구조 등 기능과 무관한 작업 |
| `test` | 테스트·검증 스크립트 |
| `style` | 포맷·공백 등 코드 의미 변화 없음 |

원칙
- **한 커밋 = 한 가지 의미.** 스모크 테스트처럼 "확인이 끝난 단위"로 커밋
- 커밋 전 `git status`로 `.env`·녹음 파일이 없는지 확인
- 예: `feat: 설정 관리 및 역할별 LLM 팩토리 구현`, `fix: Windows 이벤트 루프로 인한 psycopg 연결 오류 수정`, `refactor: 검수 루프를 서브그래프로 분리`
