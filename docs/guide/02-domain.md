# 02. 도메인 계층 (Phase 2)

> **목표:** 프레임워크(LangGraph, FastAPI)를 모르는 **순수 비즈니스 모델**을 먼저 정한다.
> 노드·API는 전부 이 파일들을 import 하므로 **가장 먼저** 만들어야 한다.
> 참고: 실습1 `planner/domain/` (enums.py, plan.py, state.py, service/*.py)

**완료 기준**
- [ ] 아래 6개 파일이 서로 순환 import 없이 불러와진다
  `uv run python -c "import mail.domain.state, mail.domain.service.workflow_service"` (src 안에서)

**이 단계에서 지킬 규칙:** `mail/domain/` 안에서는 `langgraph`, `fastapi`, `shared.infra`를 import 하지 않는다. (state.py의 `typing`/`Annotated` 정도만 허용 — 실습1도 state.py에서 langgraph의 `add_messages`만 예외로 씀)

---

## Task 2-1. `mail/domain/enums.py`

<details><summary>💡 Hint 1</summary>

- 메일 한 건이 거치는 **상태**를 순서대로 나열해 보기: 작성 중 → 승인 대기 → (승인/반려) → 발송 완료 / 실패
- 사람이 검토 화면에서 누를 수 있는 **버튼**은? 실습1은 APPROVE / REJECT / MODIFY. 우리는 "AI에게 다시 써 달라"가 MODIFY에 해당.
- 실습1처럼 `StrEnum`을 쓰면 JSON으로 바로 직렬화된다.
</details>

<details><summary>✅ Hint 3</summary>

```python
from enum import StrEnum


class MailStatus(StrEnum):
    DRAFTING = "DRAFTING"                  # 음성 분석 ~ 자가 검수 중
    WAITING_APPROVAL = "WAITING_APPROVAL"  # human_review에서 대기
    SENT = "SENT"
    REJECTED = "REJECTED"
    FAILED = "FAILED"                      # 발송 실패, 주소 미확인 등


class ReviewAction(StrEnum):
    APPROVE = "APPROVE"  # 그대로 또는 사람이 고친 내용으로 발송
    REVISE = "REVISE"    # 코멘트를 주고 AI에게 다시 작성 요청
    REJECT = "REJECT"    # 발송 취소
```
</details>

---

## Task 2-2. `mail/domain/mail.py` — 엔티티 / 값 객체

<details><summary>💡 Hint 1</summary>

- 실습1 `plan.py`: `ApprovalDecision`(값 객체, `frozen=True`), `Itinerary`(엔티티)
- 우리에게 필요한 것: 주소록 한 줄(Contact), 보낼 메일(EmailDraft), 사람의 결정(ReviewDecision), 발송 결과(SendResult)
- ReviewDecision에는 "사람이 직접 고친 제목/본문/주소"가 들어갈 수 있어야 한다 (튜터 방식: 링크에서 수정 후 승인).
</details>

<details><summary>🧩 Hint 2</summary>

```python
@dataclass(frozen=True)
class Contact: ...          # name, email

@dataclass(frozen=True)
class EmailDraft: ...       # recipient_name, recipient_email, subject, body

@dataclass(frozen=True)
class ReviewDecision: ...   # action, comment, subject, body, recipient_email (뒤 4개는 None 허용)

@dataclass(frozen=True)
class SendResult: ...       # success, message
```
</details>

<details><summary>✅ Hint 3</summary>

```python
from dataclasses import dataclass

from mail.domain.enums import ReviewAction


@dataclass(frozen=True)
class Contact:
    name: str
    email: str


@dataclass(frozen=True)
class EmailDraft:
    recipient_name: str
    recipient_email: str
    subject: str
    body: str


@dataclass(frozen=True)
class ReviewDecision:
    """검토 화면에서 사람이 내린 결정"""
    action: ReviewAction
    comment: str | None = None          # REVISE일 때 AI에게 줄 지시
    subject: str | None = None          # APPROVE일 때 사람이 고친 값 (없으면 AI 초안 그대로)
    body: str | None = None
    recipient_email: str | None = None  # 주소록에 없던 주소를 사람이 확정


@dataclass(frozen=True)
class SendResult:
    success: bool
    message: str
```
</details>

---

## Task 2-3. `mail/domain/state.py` — VoiceMailState

발제의 `VoiceMailState (TypedDict)` 입니다. **체크포인터가 저장하는 것 = 이 State 전체**라는 점을 기억하세요.

<details><summary>💡 Hint 1</summary>

- 노드 순서대로 "이 노드가 State에 무엇을 써 넣는가"를 적어 보면 필드가 나온다.
  - process_audio → 전사, 수신자 이름, 제목, 본문, 기한
  - sync_contacts → 이메일 주소, 확인 여부
  - critique → 점수, 피드백
  - refine → 반복 횟수
  - human_review → (사람이 고친 값), 상태
  - send_email → 상태, 결과 메시지
- **음성 바이너리를 State에 넣어도 될까?** 체크포인트마다 DB에 복사된다 + 개인정보. → 파일 **경로**만 넣자.
- 2장 5강 Reducer: 검수 피드백을 덮어쓰지 않고 **누적**하면, 루프를 몇 번 돌며 어떻게 좋아졌는지 발표에서 보여 줄 수 있다. 실습1 `merge_feedback` 참고.
</details>

<details><summary>🧩 Hint 2</summary>

```python
def merge_feedback(current: list[str], update: list[str] | str) -> list[str]: ...

class VoiceMailState(TypedDict, total=False):
    audio_path: str
    transcript: str
    recipient_name: str
    recipient_email: str | None
    email_verified: bool
    subject: str
    body: str
    deadline: str | None
    quality_score: int
    feedback_history: Annotated[list[str], merge_feedback]
    review_comment: str | None
    iteration_count: int
    status: str
    result_message: str
```
`total=False`는 무슨 뜻일까? (모든 키가 처음부터 있을 필요 없음)
</details>

<details><summary>✅ Hint 3</summary>

```python
from typing import Annotated, TypedDict


def merge_feedback(current: list[str] | None, update: list[str] | str | None) -> list[str]:
    """검수 피드백을 덮어쓰지 않고 누적하는 리듀서"""
    current = current or []
    if not update:
        return current
    if isinstance(update, str):
        return current + [update]
    return current + update


class VoiceMailState(TypedDict, total=False):
    # 입력
    audio_path: str                 # 변환된 wav 경로 (바이너리는 State에 넣지 않음)

    # process_audio
    transcript: str
    recipient_name: str
    subject: str
    body: str
    deadline: str | None

    # sync_contacts
    recipient_email: str | None
    email_verified: bool            # 주소록 매칭 또는 사람이 확정해야 True

    # critique / refine
    quality_score: int
    feedback_history: Annotated[list[str], merge_feedback]
    iteration_count: int

    # human_review
    review_comment: str | None      # REVISE 시 사람이 준 지시

    # 공통
    status: str                     # MailStatus 값
    result_message: str
```
</details>

---

## Task 2-4. `mail/domain/service/contact_repository.py` — Port

<details><summary>💡 Hint 1</summary>

- 실습1 `notification_service.py`처럼 `typing.Protocol` + `@runtime_checkable`
- 노드가 주소록에 원하는 일은 딱 두 가지: **이름으로 찾기**, **새 연락처 저장**
- 지금은 JSON 파일로 구현하지만, Port만 지키면 나중에 Postgres 테이블로 바꿔도 노드는 그대로다 → 발표 포인트
</details>

<details><summary>✅ Hint 3</summary>

```python
from typing import Protocol, runtime_checkable

from mail.domain.mail import Contact


@runtime_checkable
class ContactRepository(Protocol):
    async def find_by_name(self, name: str) -> Contact | None: ...
    async def save(self, contact: Contact) -> None: ...
```
</details>

---

## Task 2-5. `mail/domain/service/email_sender.py` — Port

<details><summary>✅ Hint 3</summary>

```python
from typing import Protocol, runtime_checkable

from mail.domain.mail import EmailDraft, SendResult


@runtime_checkable
class EmailSender(Protocol):
    async def send(self, draft: EmailDraft) -> SendResult: ...
```
</details>

`SEND_MODE=console`이면 ConsoleSender, `smtp`면 SmtpSender — 어느 쪽을 쓸지는 **wiring**이 정한다. 노드는 `EmailSender`만 안다.

---

## Task 2-6. `mail/domain/service/workflow_service.py` — 워크플로우 엔진 Port

<details><summary>💡 Hint 1</summary>

- 실습1 `PlannerWorkflowEngine`과 `WorkflowExecutionResult`를 우리 도메인에 맞게 옮기기
- 엔진에게 시킬 일: ① 새 음성으로 시작 ② 사람 결정으로 재개 ③ 지금 상태 조회(검토 페이지용) ④ 이력 조회(발제의 history API)
- Time Travel(`rollback_to_checkpoint`)은 이번엔 뺀다 (리뷰 메모)
</details>

<details><summary>✅ Hint 3</summary>

```python
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from mail.domain.enums import MailStatus
from mail.domain.mail import ReviewDecision


@dataclass(frozen=True)
class WorkflowExecutionResult:
    thread_id: str
    status: MailStatus
    is_interrupted: bool
    values: dict[str, Any] = field(default_factory=dict)  # 현재 State 스냅샷
    interrupt_payload: dict[str, Any] | None = None


@runtime_checkable
class MailWorkflowEngine(Protocol):
    async def start(self, thread_id: str, audio_path: str) -> WorkflowExecutionResult: ...
    async def resume(self, thread_id: str, decision: ReviewDecision) -> WorkflowExecutionResult: ...
    async def get_current(self, thread_id: str) -> WorkflowExecutionResult: ...
    async def get_history(self, thread_id: str) -> list[dict[str, Any]]: ...
```
</details>

> ⚠️ **Reducer 주의:** 이 프로젝트 그래프는 노드가 한 줄로(순차) 실행되므로 리듀서가 없는 필드는 그냥 덮어쓰기됩니다. 하지만 **여러 노드가 같은 단계에서 병렬로** 같은 키를 쓰면, 리듀서가 없는 키는 덮어쓰기가 아니라 `InvalidUpdateError` 충돌 에러가 날 수 있습니다. 나중에 병렬 노드(예: 검수 기준별 동시 채점)를 추가한다면 해당 키에 리듀서를 꼭 지정하세요. (2장 5강)

📝 **TIL 거리:** Protocol(구조적 타이핑) vs ABC 상속, `@runtime_checkable`의 한계, 값 객체를 `frozen=True`로 두는 이유
