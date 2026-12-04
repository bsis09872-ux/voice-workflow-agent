# 07. 확장 (Phase 7) — 일요일

> 기본 흐름(01~06)이 **라이브로 끝까지 돌아간 다음에만** 시작하세요. 우선순위 순서로 정리했습니다.
> ⚠️ 이 파일은 방향과 힌트 1~2단계까지 정리되어 있습니다.

| 순위 | 확장 | 리뷰/교안 근거 | 예상 시간 |
| --- | --- | --- | --- |
| 1 | 서브그래프: critique↔refine 루프 분리 | 리뷰 "서브그래프로 효율", 2장 6강 | 1h |
| 2 | 콜백/스트리밍: 노드 진행 상황 로그·화면 표시 | 리뷰 "콜백 함수", 3장 6강 | 1~2h |
| 3 | MCP: 프롬프트 관리 또는 발송 도구 | 리뷰 "MCP 넣어도 좋을 듯", 실습 공통 FastMCP | 2h |
| 4 | SMTP 실제 발송 (allowlist만) | 수업 안내 "패키지·도구 연동" | 1h |
| 5 | Langfuse 관제 | 5장 1강 | 1h (Docker 별도 필요) |

---

## 7-1. 서브그래프 — `infrastructure/langgraph/quality_subgraph.py` (새 파일)

<details><summary>💡 Hint 1</summary>

- 서브그래프 = **컴파일된 그래프를 노드로 add_node** 하는 것. 부모와 State 키를 공유하면 값이 그대로 오간다.
- 서브그래프 안: `critique_draft` → (조건) → `refine_draft` → `critique_draft` … → 통과 시 END
- 사람이 REVISE를 누르면 "보완부터" 시작해야 한다 → 서브그래프 시작 지점을 조건부로: `review_comment`가 있으면 refine, 없으면 critique (`add_conditional_edges(START, ...)`)
- 체크포인터는 부모 것을 자동으로 쓴다 (서브그래프 compile 시 따로 넣지 않음)
- 그래프 그림(`draw_mermaid(xray=True)`)으로 전/후 비교 → 발표 슬라이드
</details>

<details><summary>🧩 Hint 2</summary>

```python
def build_quality_subgraph(nodes: MailNodes) -> StateGraph: ...
# workflow.py
workflow.add_node("quality_loop", build_quality_subgraph(nodes).compile())
# sync_contacts → quality_loop → human_review
# human_review ─REVISE→ quality_loop
```
</details>

## 7-2. 콜백 / 스트리밍

<details><summary>💡 Hint 1</summary>

- **콜백:** `langchain_core.callbacks.AsyncCallbackHandler`를 상속해 `on_chain_start/end` 등에서 노드 이름·소요 시간 로그 → `config["callbacks"] = [handler]` (실습1이 Langfuse 핸들러를 넣던 자리)
- **스트리밍:** `ainvoke` 대신 `app.astream(input, config, stream_mode="updates")` → 노드가 끝날 때마다 `{노드명: 변경값}`이 나온다
- 화면에 실시간으로 보내려면 FastAPI `StreamingResponse` + Server-Sent Events. 시간이 부족하면 서버 로그로만 보여 줘도 시연 효과가 있다
</details>

## 7-3. MCP

<details><summary>💡 Hint 1</summary>

- 실습 공통 FastMCP 서버를 참고해 **같은 레포 안 별도 폴더**(`mcp_server/`)로 띄우기. `uv add fastmcp mcp`
- 용도 A — 프롬프트 관리: FastMCP `@mcp.prompt()`로 검수 기준 프롬프트를 서버에 두고, 노드는 `session.get_prompt(...)`로 받아 씀 → 프롬프트를 고쳐도 에이전트 재배포 불필요
- 용도 B — 발송 도구: `@mcp.tool()`로 `send_email` 도구 → `McpEmailSender`(EmailSender Port 구현체) 하나 추가. wiring에서 `SEND_MODE=mcp`로 교체 → **DIP 시연**
- 실습1 `shared/infra/remote_mcp.py`(`RemoteMCPSessionFactory`)를 그대로 재사용
</details>

> ⚠️ **전송 방식 구분 (SSE vs Streamable HTTP)**
> - 실습에서 쓴 **SSE** 방식은 엔드포인트가 둘입니다: `GET /sse`(서버→클라이언트 스트림 유지) + `POST /messages?session_id=...`(클라이언트→서버 요청). 실습 공통 교안의 Postman 테스트가 탭 2개를 쓰는 이유입니다.
> - **Streamable HTTP** 방식은 엔드포인트가 하나(`/mcp`)지만, 그렇다고 HTTP 연결이 하나라는 뜻은 아닙니다. 요청마다 별도 HTTP 요청이 오가고, 필요할 때만 응답을 스트림으로 보냅니다.
> - "단일 엔드포인트"와 "단일 연결"을 섞어 말하지 않도록 주의하세요. 이 프로젝트는 실습과 같은 **SSE**로 진행합니다.

## 7-4. SMTP 실제 발송 — `infrastructure/sender/smtp_sender.py`

<details><summary>💡 Hint 1</summary>

- 발제 기준은 **콘솔 로깅**이 기본. SMTP는 선택 확장이며 기본값은 계속 `SEND_MODE=console`
- `smtplib.SMTP_SSL("smtp.gmail.com", 465)` + Gmail **앱 비밀번호** (계정 비밀번호 아님). 키 이름 예: `SMTP_USER`, `SMTP_APP_PASSWORD` (시스템 환경변수)
- `smtplib`은 동기 → `asyncio.to_thread`로 감싸기
- **allowlist 검사**: `settings.SEND_ALLOWLIST`에 없는 주소면 보내지 않고 `SendResult(False, ...)` → 시연 중 실수 발송 방지
</details>

## 7-5. Langfuse

<details><summary>💡 Hint 1</summary>

- 실습 공통 Langfuse 교안대로 Docker로 설치. 우리 Postgres와 포트(5432)가 겹치므로 Langfuse 쪽 postgres를 5433으로 (교안에 나온 방법)
- 실습1 `shared/infra/observability.py` 그대로 → 엔진의 `config`에 `"callbacks": [handler]`, `metadata.langfuse_session_id = thread_id`
- 노트북 8GB(맥북)에서는 Docker 컨테이너가 많아지면 무거우니 시연은 레노버에서
</details>

## 7-6. (도전) 3장 4강 `update_state` 활용

<details><summary>💡 Hint 1</summary>

- 아이디어: 검토 페이지에 "임시 저장" 버튼 → 승인 전 수정본을 `app.aupdate_state(config, {"subject": ..., "body": ...})`로 체크포인트에 저장
- ⚠️ 우리는 `interrupt()`가 **노드 안에서** 대기 중이라, `update_state`(특히 `as_node`)가 대기 중인 작업이나 다음 노드에 어떤 영향을 주는지 반드시 `try_graph.py`로 먼저 실험하세요. 3장 4강은 `interrupt_before` 기준 예제입니다.
- 기본 흐름에서는 수정본을 `Command(resume=...)`에 담아 보내는 방식(실습1 패턴)으로 충분합니다.
</details>
