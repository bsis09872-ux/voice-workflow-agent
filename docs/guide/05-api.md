# 05. 응용 서비스 · API · 의존성 조립 (Phase 5)

> **목표:** Swagger(`/docs`)에서 음성 파일 업로드 → 초안 + 검토 링크 응답 → 검토 API로 승인 → 이력 조회까지 된다.
> 참고: 실습1 `application/service.py`, `presentation/*`, `wiring/planner.py`, `main.py`

**작성 순서:** application/service → presentation/schemas → presentation/dependencies → routers/v1/router → wiring/mail → 🔁 wiring/\_\_init\_\_ → 🔁 main

**완료 기준**
- [ ] `POST /v1/voice-mail/process` (샘플 파일 업로드) → `status: WAITING_APPROVAL`, `review_url` 포함
- [ ] `POST /v1/voice-mail/{thread_id}/review` `{"action": "APPROVE"}` → `status: SENT`
- [ ] `GET /v1/voice-mail/{thread_id}/history` → 단계별 스냅샷 목록
- [ ] 승인 대기 중이 아닌 thread에 review 요청 → 400 + `APIResponse.fail` 모양

---

## Task 5-1. `mail/application/service.py`

<details><summary>💡 Hint 1</summary>

- 실습1 `PlannerApplicationService`: 엔진 Port만 받아서 유스케이스를 조합. **LangGraph·FastAPI import 없음**
- 우리 유스케이스: 초안 만들기(시작) / 검토 결정 반영 / 현재 상태 / 이력
- 검토 링크(`APP_BASE_URL/review/{thread_id}`)는 누가 만드는 게 맞을까? → "승인 대기면 링크를 준다"는 **업무 규칙**이니 여기
- 실습1은 interrupt가 나면 Slack 알림을 보냈다. 우리는 링크를 응답에 담아 준다 (주말에 MCP/Slack으로 확장 가능)
</details>

<details><summary>🧩 Hint 2</summary>

```python
class MailApplicationService:
    def __init__(self, workflow_engine: MailWorkflowEngine, base_url: str): ...
    def review_url(self, thread_id: str) -> str: ...
    async def create_draft(self, thread_id: str, audio_path: str) -> WorkflowExecutionResult: ...
    async def submit_review(self, thread_id: str, decision: ReviewDecision) -> WorkflowExecutionResult: ...
    async def get_current(self, thread_id: str) -> WorkflowExecutionResult: ...
    async def get_history(self, thread_id: str) -> list[dict]: ...
```
`base_url`을 settings에서 직접 읽지 않고 생성자로 받는 이유는? (application 계층을 설정 모듈에서도 떼어 놓기 → 테스트 쉬움)
</details>

---

## Task 5-2. `mail/presentation/schemas.py` — 요청/응답 DTO

<details><summary>💡 Hint 1</summary>

- 요청: 검토 결정 (`action`, `comment`, `subject`, `body`, `recipient_email`) — 실습1 `ManualApprovalRequest` 참고
- 응답: thread_id, status, is_interrupted, review_url, 그리고 화면에 보여 줄 초안 필드(수신자, 주소, 확인 여부, 제목, 본문, 점수, 피드백 이력, 결과 메시지)
- 음성 업로드는 JSON이 아니라 `multipart/form-data` → DTO가 아니라 라우터 인자(`UploadFile`, `Form`)로 받는다
</details>

<details><summary>✅ Hint 3</summary>

```python
from pydantic import BaseModel, Field

from mail.domain.enums import ReviewAction


class ReviewDecisionRequest(BaseModel):
    action: ReviewAction
    comment: str | None = Field(default=None, description="REVISE 시 AI에게 줄 지시 / REJECT 사유")
    subject: str | None = None
    body: str | None = None
    recipient_email: str | None = Field(default=None, description="주소록에 없던 주소를 확정할 때")


class MailWorkflowResponse(BaseModel):
    thread_id: str
    status: str
    is_interrupted: bool
    review_url: str | None = None
    recipient_name: str | None = None
    recipient_email: str | None = None
    email_verified: bool = False
    subject: str | None = None
    body: str | None = None
    quality_score: int | None = None
    feedback_history: list[str] = []
    result_message: str | None = None
```
</details>

---

## Task 5-3. `mail/presentation/dependencies.py`

실습1과 같은 **플레이스홀더** 패턴: 여기서는 `NotImplementedError`만 던지고, 진짜 객체는 wiring이 `dependency_overrides`로 끼워 넣습니다.

<details><summary>✅ Hint 3</summary>

```python
from mail.application.service import MailApplicationService


def provide_mail_service() -> MailApplicationService:
    raise NotImplementedError("MailApplicationService가 바인딩되지 않았습니다.")
```
</details>

---

## Task 5-4. `mail/presentation/routers/v1/router.py`

| 메서드 | 경로 | 역할 |
| --- | --- | --- |
| POST | `/v1/voice-mail/process` | 음성 업로드 → 변환 → 그래프 시작 → interrupt까지 |
| GET | `/v1/voice-mail/{thread_id}` | 현재 상태 (검토 페이지가 사용) |
| POST | `/v1/voice-mail/{thread_id}/review` | 사람 결정으로 재개 |
| GET | `/v1/voice-mail/{thread_id}/history` | 체크포인트 이력 (발제 요구) |

<details><summary>💡 Hint 1</summary>

- 업로드: `file: UploadFile = File(...)`, `thread_id: str | None = Form(None)` → 없으면 `uuid4`로 생성
- 받은 파일은 `tmp/uploads/`에 저장 → `convert_to_wav` → wav 경로를 서비스에 전달 (`.gitignore`에 `tmp/` 추가)
- 결과 → 응답 DTO 변환 코드가 4개 엔드포인트에 반복된다 → `_to_response(result, service)` 헬퍼로 묶기
- 모든 응답은 `APIResponse.ok(data=...)`로 감싸기 (실습1)
</details>

<details><summary>✅ Hint 3 (process 엔드포인트와 헬퍼만)</summary>

```python
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from mail.application.service import MailApplicationService
from mail.domain.mail import ReviewDecision
from mail.domain.service.workflow_service import WorkflowExecutionResult
from mail.presentation.dependencies import provide_mail_service
from mail.presentation.schemas import MailWorkflowResponse, ReviewDecisionRequest
from shared.core.schemas import APIResponse
from shared.infra.audio import convert_to_wav

router = APIRouter(prefix="/v1/voice-mail", tags=["Voice Mail"])
UPLOAD_DIR = Path("tmp/uploads")


def _to_response(res: WorkflowExecutionResult, service: MailApplicationService) -> MailWorkflowResponse:
    v = res.values
    return MailWorkflowResponse(
        thread_id=res.thread_id,
        status=str(res.status),
        is_interrupted=res.is_interrupted,
        review_url=service.review_url(res.thread_id) if res.is_interrupted else None,
        recipient_name=v.get("recipient_name"),
        recipient_email=v.get("recipient_email"),
        email_verified=v.get("email_verified", False),
        subject=v.get("subject"),
        body=v.get("body"),
        quality_score=v.get("quality_score"),
        feedback_history=v.get("feedback_history", []),
        result_message=v.get("result_message"),
    )


@router.post("/process", response_model=APIResponse[MailWorkflowResponse], status_code=status.HTTP_201_CREATED)
async def process_voice_mail(
    file: UploadFile = File(...),
    thread_id: str | None = Form(default=None),
    service: MailApplicationService = Depends(provide_mail_service),
):
    thread_id = thread_id or uuid.uuid4().hex
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = UPLOAD_DIR / f"{thread_id}{Path(file.filename or 'audio.webm').suffix}"
    raw_path.write_bytes(await file.read())

    wav_path = await convert_to_wav(raw_path)
    res = await service.create_draft(thread_id, str(wav_path))
    return APIResponse.ok(data=_to_response(res, service))


@router.post("/{thread_id}/review", response_model=APIResponse[MailWorkflowResponse])
async def submit_review(
    thread_id: str,
    req: ReviewDecisionRequest,
    service: MailApplicationService = Depends(provide_mail_service),
):
    decision = ReviewDecision(**req.model_dump())
    res = await service.submit_review(thread_id, decision)
    return APIResponse.ok(data=_to_response(res, service))

# GET /{thread_id}, GET /{thread_id}/history 는 직접 작성
```
</details>

---

## Task 5-5. `wiring/mail.py` → 🔁 `wiring/__init__.py` → 🔁 `main.py`

<details><summary>💡 Hint 1</summary>

- 실습1 `wiring/planner.py`와 같은 역할: **구현체를 고르고 → 조립하고 → `dependency_overrides`로 등록**
- `SEND_MODE`에 따라 발송기를 고르는 곳이 바로 여기 (DIP 발표 포인트: 노드·서비스 코드는 한 줄도 안 바뀜)
- 조립 순서: 주소록 Adapter, 발송 Adapter → `MailNodes` → `LangGraphMailEngine(db_manager, nodes)` → `MailApplicationService(engine, base_url)`
- 🔁 `wiring/__init__.py`의 `wire_dependencies`에 `wire_mail_dependencies(app)` 추가
- 🔁 `main.py`에 `app.include_router(mail_router)` 추가
</details>

<details><summary>✅ Hint 3</summary>

```python
from fastapi import FastAPI

from mail.application.service import MailApplicationService
from mail.domain.service.email_sender import EmailSender
from mail.infrastructure.contacts.json_contact_repository import JsonContactRepository
from mail.infrastructure.langgraph.engine import LangGraphMailEngine
from mail.infrastructure.langgraph.nodes import MailNodes
from mail.infrastructure.sender.console_sender import ConsoleEmailSender
from mail.presentation.dependencies import provide_mail_service
from shared.core.config import settings
from shared.infra.database import db_manager


def _create_sender() -> EmailSender:
    if settings.SEND_MODE == "smtp":
        from mail.infrastructure.sender.smtp_sender import SmtpEmailSender  # 주말에 구현
        return SmtpEmailSender()
    return ConsoleEmailSender()


contact_repo = JsonContactRepository()
nodes = MailNodes(contact_repo=contact_repo, sender=_create_sender())
engine = LangGraphMailEngine(db_manager=db_manager, nodes=nodes)
mail_service = MailApplicationService(workflow_engine=engine, base_url=settings.APP_BASE_URL)


def wire_mail_dependencies(app: FastAPI) -> None:
    app.dependency_overrides.update({provide_mail_service: lambda: mail_service})
```
</details>

📝 **TIL 거리:** `dependency_overrides`로 하는 DI, `UploadFile`과 `multipart/form-data`, 응답 표준화(`APIResponse`)
