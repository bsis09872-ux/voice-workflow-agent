# 04. 그래프 조립과 실행 엔진 (Phase 4)

> **목표:** 노드를 StateGraph로 연결하고, ① MemorySaver로 멈춤/재개를 먼저 확인한 뒤 ② AsyncPostgresSaver 엔진으로 바꾼다.
> 참고: 1장 5~6강(조건부 엣지·루프), 2장 3강(Self-Correction), 3장 2~3강(영속성·interrupt), 실습1 `workflow.py`, `engine.py`

**완료 기준**
- [ ] 점수 미달 샘플(s3)에서 critique ↔ refine 루프가 최대 2회 돌고 human_review로 간다
- [ ] `snapshot.next == ('human_review',)` 에서 멈춘다
- [ ] `Command(resume={"action": "APPROVE"})`로 재개 → 콘솔 발송 로그
- [ ] 같은 흐름을 Postgres 체크포인터로 실행하고, **서버/스크립트를 껐다 켠 뒤에도** 같은 thread_id로 재개된다

---

## Task 4-1. `mail/infrastructure/langgraph/workflow.py`

<details><summary>💡 Hint 1</summary>

- 라우팅 함수는 2개: **critique 다음**(통과 → 사람 검토 / 미달 → 보완), **human_review 다음**(APPROVE / REVISE / REJECT)
- 발제 분기 조건: `quality_score >= 4` **또는** `iteration_count >= 2` → 다음 단계. 숫자는 config에서.
- refine 다음은 항상 critique (순환). 순환의 종료 조건이 바로 위 `iteration_count` — 1장 6강 "무한 루프 방지"
- 실습1처럼 `build_workflow_graph()`는 **컴파일 전** StateGraph를 돌려준다. 체크포인터는 엔진이 붙인다. 왜 이렇게 나눴을까?
</details>

<details><summary>🧩 Hint 2</summary>

```python
def route_after_critique(state: VoiceMailState) -> str: ...   # "human_review" | "refine_draft"
def route_after_review(state: VoiceMailState) -> str: ...     # "send_email" | "refine_draft" | END

def build_workflow_graph(nodes: MailNodes) -> StateGraph:
    workflow = StateGraph(VoiceMailState)
    # add_node × 6
    # START → process_audio → sync_contacts → critique_draft
    # critique_draft ─(조건)→ human_review | refine_draft
    # refine_draft → critique_draft
    # human_review ─(조건)→ send_email | refine_draft | END
    # send_email → END
    return workflow
```
</details>

<details><summary>✅ Hint 3</summary>

```python
from langgraph.graph import END, START, StateGraph

from mail.domain.enums import ReviewAction
from mail.domain.state import VoiceMailState
from mail.infrastructure.langgraph.nodes import MailNodes
from shared.core.config import settings


def route_after_critique(state: VoiceMailState) -> str:
    passed = state.get("quality_score", 0) >= settings.CRITIQUE_PASS_SCORE
    exhausted = state.get("iteration_count", 0) >= settings.MAX_REFINE_ITERATIONS
    return "human_review" if passed or exhausted else "refine_draft"


def route_after_review(state: VoiceMailState) -> str:
    action = state.get("review_action")
    if action == ReviewAction.APPROVE:
        return "send_email"
    if action == ReviewAction.REVISE:
        return "refine_draft"
    return END


def build_workflow_graph(nodes: MailNodes) -> StateGraph:
    workflow = StateGraph(VoiceMailState)

    workflow.add_node("process_audio", nodes.process_audio)
    workflow.add_node("sync_contacts", nodes.sync_contacts)
    workflow.add_node("critique_draft", nodes.critique_draft)
    workflow.add_node("refine_draft", nodes.refine_draft)
    workflow.add_node("human_review", nodes.human_review)
    workflow.add_node("send_email", nodes.send_email)

    workflow.add_edge(START, "process_audio")
    workflow.add_edge("process_audio", "sync_contacts")
    workflow.add_edge("sync_contacts", "critique_draft")
    workflow.add_conditional_edges(
        "critique_draft", route_after_critique,
        {"human_review": "human_review", "refine_draft": "refine_draft"},
    )
    workflow.add_edge("refine_draft", "critique_draft")
    workflow.add_conditional_edges(
        "human_review", route_after_review,
        {"send_email": "send_email", "refine_draft": "refine_draft", END: END},
    )
    workflow.add_edge("send_email", END)
    return workflow
```
</details>

> 💭 REVISE로 다시 보완할 때 `iteration_count`가 이미 2라면? critique 후 바로 human_review로 돌아온다. 의도한 동작인지 생각해 보고, 아니라면 REVISE 때 횟수를 초기화할지 결정해서 `decisions.md`에 적어 두세요.

---

## Task 4-2. `scripts/try_graph.py` — MemorySaver로 멈춤/재개 확인

Postgres를 붙이기 전에, 메모리 체크포인터로 **그래프 로직만** 먼저 검증합니다 (3장 3강 실습과 같은 흐름).

<details><summary>💡 Hint 1</summary>

- `compile(checkpointer=MemorySaver())` — interrupt는 체크포인터가 없으면 동작하지 않는다 (리뷰 메모: "HITL에도 체크포인터가 있어야")
- `config = {"configurable": {"thread_id": "..."}}`
- 노드가 async라서 `ainvoke`, `aget_state`
- 멈춘 뒤: `snapshot.next`, `snapshot.tasks[0].interrupts[0].value` (실습1 engine.py)
- 재개: `await app.ainvoke(Command(resume={...}), config)`
- 그래프 그림 확인: `print(app.get_graph().draw_mermaid())` → 결과를 mermaid.live에 붙여 보기 (발표 자료로도 사용)
</details>

<details><summary>✅ Hint 3</summary>

```python
# 실행: cd src → uv run python -m scripts.try_graph ../samples/s3_vague.wav
import asyncio
import sys
import uuid

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from mail.infrastructure.contacts.json_contact_repository import JsonContactRepository
from mail.infrastructure.langgraph.nodes import MailNodes
from mail.infrastructure.langgraph.workflow import build_workflow_graph
from mail.infrastructure.sender.console_sender import ConsoleEmailSender
from shared.infra.audio import convert_to_wav


async def main(src: str) -> None:
    nodes = MailNodes(JsonContactRepository(), ConsoleEmailSender())
    app = build_workflow_graph(nodes).compile(checkpointer=MemorySaver())
    print(app.get_graph().draw_mermaid())

    config = {"configurable": {"thread_id": f"try-{uuid.uuid4().hex[:8]}"}}
    await app.ainvoke({"audio_path": str(await convert_to_wav(src))}, config)

    snapshot = await app.aget_state(config)
    print("다음 노드:", snapshot.next)
    payload = snapshot.tasks[0].interrupts[0].value
    print("검토 요청:", payload["subject"], payload["quality_score"], payload["feedback_history"])

    action = input("APPROVE / REVISE / REJECT > ").strip().upper()
    resume: dict = {"action": action}
    if action == "REVISE":
        resume["comment"] = input("AI에게 줄 지시 > ")
    if action == "APPROVE" and not payload["email_verified"]:
        resume["recipient_email"] = input("수신자 주소 확정 > ")

    result = await app.ainvoke(Command(resume=resume), config)
    print("최종 상태:", result.get("status"), result.get("result_message"))
    print("다음 노드:", (await app.aget_state(config)).next)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
```
</details>

**여기서 꼭 관찰할 것 (발표 재료)**
- s3 샘플의 `feedback_history`가 회차별로 쌓이는지 (리듀서 동작)
- REVISE 후 다시 human_review에서 멈추는지 (`snapshot.next`)

---

## Task 4-3. `mail/infrastructure/langgraph/engine.py` — AsyncPostgresSaver 엔진

실습1 `LangGraphPlannerEngine`을 우리 Port(`MailWorkflowEngine`)에 맞게 옮깁니다.

<details><summary>💡 Hint 1</summary>

- 실습1 패턴: 요청마다 `async with db_manager.pool.connection() as conn:` → `AsyncPostgresSaver(conn)` → `graph.compile(checkpointer=...)` → `ainvoke`
- 엔진 생성자에서 `build_workflow_graph(nodes)`를 한 번만 해 두고, 컴파일만 요청마다
- `is_interrupted = bool(snapshot.next)` → 상태를 `WAITING_APPROVAL`로 계산 (State에 따로 쓰지 않아도 됨)
- `resume` 전에 "지금 승인 대기 중인가?"를 확인하고 아니면 `BadRequestException` (실습1과 동일)
- `get_history`: `app.aget_state_history(config)` → 각 스냅샷의 `metadata["step"]`, `next`, `created_at`, 주요 값만 골라 dict로
- 체크포인트 저장 시 Windows 이벤트 루프 에러가 나면 `01-setup.md` Task 1-7의 경고 참고
</details>

<details><summary>🧩 Hint 2</summary>

```python
class LangGraphMailEngine(MailWorkflowEngine):
    def __init__(self, db_manager: DatabaseManager, nodes: MailNodes): ...

    def _config(self, thread_id: str) -> dict: ...
    def _to_result(self, thread_id: str, snapshot) -> WorkflowExecutionResult: ...

    async def start(self, thread_id: str, audio_path: str) -> WorkflowExecutionResult: ...
    async def resume(self, thread_id: str, decision: ReviewDecision) -> WorkflowExecutionResult: ...
    async def get_current(self, thread_id: str) -> WorkflowExecutionResult: ...
    async def get_history(self, thread_id: str) -> list[dict]: ...
```
`_to_result` 하나로 start/resume/get_current가 같은 모양의 결과를 돌려주게 하면 중복이 줄어든다.
</details>

<details><summary>✅ Hint 3</summary>

```python
from dataclasses import asdict

from langgraph.types import Command

from mail.domain.enums import MailStatus
from mail.domain.mail import ReviewDecision
from mail.domain.service.workflow_service import MailWorkflowEngine, WorkflowExecutionResult
from mail.infrastructure.langgraph.nodes import MailNodes
from mail.infrastructure.langgraph.workflow import build_workflow_graph
from shared.core.exceptions import BadRequestException, NotFoundException
from shared.core.logger import get_logger
from shared.infra.database import DatabaseManager

logger = get_logger(__name__)


class LangGraphMailEngine(MailWorkflowEngine):
    def __init__(self, db_manager: DatabaseManager, nodes: MailNodes):
        self._db = db_manager
        self._graph = build_workflow_graph(nodes)

    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    @staticmethod
    def _to_result(thread_id: str, snapshot) -> WorkflowExecutionResult:
        values = dict(snapshot.values or {})
        is_interrupted = bool(snapshot.next)
        payload = None
        if is_interrupted and snapshot.tasks and snapshot.tasks[0].interrupts:
            payload = snapshot.tasks[0].interrupts[0].value
        status = MailStatus.WAITING_APPROVAL if is_interrupted else MailStatus(values.get("status", MailStatus.DRAFTING))
        return WorkflowExecutionResult(thread_id, status, is_interrupted, values, payload)

    async def start(self, thread_id: str, audio_path: str) -> WorkflowExecutionResult:
        async with self._db.pool.connection() as conn:
            app = self._graph.compile(checkpointer=self._db.get_checkpointer(conn))
            config = self._config(thread_id)
            await app.ainvoke({"audio_path": audio_path}, config)
            return self._to_result(thread_id, await app.aget_state(config))

    async def resume(self, thread_id: str, decision: ReviewDecision) -> WorkflowExecutionResult:
        async with self._db.pool.connection() as conn:
            app = self._graph.compile(checkpointer=self._db.get_checkpointer(conn))
            config = self._config(thread_id)
            if not (await app.aget_state(config)).next:
                raise BadRequestException("현재 승인 대기 중인 메일이 아닙니다.")
            resume_value = {k: v for k, v in asdict(decision).items() if v is not None}
            await app.ainvoke(Command(resume=resume_value), config)
            return self._to_result(thread_id, await app.aget_state(config))

    async def get_current(self, thread_id: str) -> WorkflowExecutionResult:
        async with self._db.pool.connection() as conn:
            app = self._graph.compile(checkpointer=self._db.get_checkpointer(conn))
            snapshot = await app.aget_state(self._config(thread_id))
            if not snapshot.values:
                raise NotFoundException("해당 thread_id의 메일이 없습니다.")
            return self._to_result(thread_id, snapshot)

    async def get_history(self, thread_id: str) -> list[dict]:
        async with self._db.pool.connection() as conn:
            app = self._graph.compile(checkpointer=self._db.get_checkpointer(conn))
            history = []
            async for snap in app.aget_state_history(self._config(thread_id)):
                history.append({
                    "step": snap.metadata.get("step") if snap.metadata else None,
                    "next": list(snap.next),
                    "created_at": snap.created_at,
                    "quality_score": snap.values.get("quality_score"),
                    "iteration_count": snap.values.get("iteration_count"),
                    "status": snap.values.get("status"),
                })
            return history
```
> `asdict(decision)`의 `action`은 `ReviewAction`(StrEnum)이라 문자열처럼 비교된다.
</details>

**확인 방법:** Phase 5 API 전에 `scripts/try_engine.py`를 만들어 `db_manager.initialize()` → `engine.start()` → 스크립트 종료 → 다시 실행해서 `engine.get_current()` → `engine.resume()` 까지 해 보세요. 껐다 켜도 이어지면 **PostgresSaver 영속성 확인 완료**.

```powershell
# 저장된 체크포인트 직접 보기
docker exec -it voicemail-postgres psql -U postgres -d voicemail_db -c "select thread_id, checkpoint_id from checkpoints order by checkpoint_id desc limit 5;"
```

---

## 다음 단계 미리보기: 서브그래프 (리뷰 권장, 07에서 구현)

critique ↔ refine 루프는 "입력: 초안 / 출력: 검수 통과한 초안"인 **독립된 부품**입니다. 2장 6강처럼 별도 StateGraph로 떼어 내 메인 그래프에 노드 하나(`quality_loop`)로 넣으면 그래프 그림이 단순해지고, 나중에 다른 워크플로우(예: 일정 등록)에서도 재사용할 수 있습니다. **기본 흐름이 다 돌아간 다음** 리팩터링하세요.

📝 **TIL 거리:** 조건부 엣지 매핑 dict, `interrupt` vs `interrupt_before`, `snapshot.next`/`tasks`/`interrupts`, `aget_state_history`
