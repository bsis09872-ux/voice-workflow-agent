# 06. 화면 (Phase 6) — 토요일

> **목표:** 브라우저에서 ① 녹음 버튼으로 요청 → ② 검토 링크 페이지에서 수정·승인 → ③ 결과 확인. 월요일 **라이브 시연**용.
> ✅ **12/4 결정: Jinja2** (발제 기술 스택 명시, 서버 하나, 튜터식 검토 링크). 아래 6-1을 따르세요.
> ⚠️ 이 파일은 힌트 1~2단계까지 정리되어 있습니다.

## 6-0. (참고) Jinja2 vs Streamlit 비교 — 결정 근거

| 기준 | Jinja2 (발제 명시) | Streamlit |
| --- | --- | --- |
| 언어 | Python + **녹음용 JavaScript 30줄 정도** (브라우저 마이크는 JS로만 접근 가능) | **Python만** (`st.audio_input`이 녹음 버튼 제공) |
| 서버 | FastAPI 하나에 화면까지 (프로세스 1개) | FastAPI + Streamlit 따로 (프로세스 2개, 포트 2개) |
| 폴더 구조 | `mail/presentation/templates/` — 지금 구조 그대로 | `src/frontend/app.py` 같은 새 폴더 |
| 튜터식 검토 링크 | `GET /review/{thread_id}` 서버 렌더링 — 자연스러움 | `?thread_id=...` 쿼리 파라미터로 구현 |
| 발제 일치 | ✅ 기술 스택 표에 Jinja2 | ✕ (설명 필요) |

JavaScript/TypeScript로 프론트를 따로 만들면 언어는 통일되지만 백엔드까지 바꿔야 하고 폴더도 둘로 나뉘어서 이번 일정에는 맞지 않습니다.

**권장:** 발제와 지금 폴더 구조를 그대로 살리는 **Jinja2**. 녹음 JS는 "마이크 켜기 → 녹음 → 끄면 파일로 업로드" 한 가지 일만 하는 작은 스크립트라 예외로 둘 만합니다.
**Python만 쓰는 게 더 중요하다면** Streamlit도 충분히 좋은 선택입니다. 이 경우 백엔드 API(05)는 그대로 두고, Streamlit은 API를 호출하는 클라이언트 역할만 합니다.

> 결정 기록: `docs/decisions.md` (12/4, Jinja2 확정)

---

## 6-1. (Jinja2 기준) 작업 순서

| 순서 | 파일 | 할 일 |
| --- | --- | --- |
| 1 | `mail/presentation/routers/v1/pages.py` (새 파일) | `GET /` 녹음 화면, `GET /review/{thread_id}` 검토 화면 |
| 2 | `templates/index.html` | 녹음 버튼 + 업로드 + 결과에 검토 링크 표시 |
| 3 | `templates/review.html` (새 파일) | 수신자 주소(미확인 시 경고), 제목·본문 편집 폼, 점수·피드백 이력, 승인/재작성/반려 버튼 |
| 🔁 | `main.py` | pages 라우터 등록 |

<details><summary>💡 Hint 1</summary>

- FastAPI에서 Jinja2: `from fastapi.templating import Jinja2Templates` → `templates.TemplateResponse(request, "index.html", {...})`
- 템플릿 폴더 경로는 `Path(__file__)` 기준으로 잡기 (`--app-dir src` 실행 위치 문제 방지)
- 녹음: 검색어 `MediaRecorder getUserMedia`. 버튼 1번 클릭 → `start()`, 2번 클릭 → `stop()` → `ondataavailable`로 모은 조각을 `Blob`으로 → `FormData`에 담아 `fetch("/v1/voice-mail/process", {method: "POST", body: form})`
- `localhost`는 http여도 마이크 권한이 나온다. 다른 기기에서 접속하면 https가 필요하다 → 시연은 같은 노트북에서
- 검토 화면의 버튼 3개는 같은 `POST /v1/voice-mail/{thread_id}/review`에 `action`만 다르게 보내면 된다
- 처리에 수 초~수십 초 걸린다 → "분석 중..." 표시가 있어야 라이브 시연 때 덜 불안하다 (07의 스트리밍으로 개선 가능)
</details>

<details><summary>🧩 Hint 2</summary>

```python
# pages.py
router = APIRouter(tags=["Pages"])
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[2] / "templates")

@router.get("/", response_class=HTMLResponse)
async def index(request: Request): ...

@router.get("/review/{thread_id}", response_class=HTMLResponse)
async def review_page(request: Request, thread_id: str, service = Depends(provide_mail_service)):
    # service.get_current(thread_id) → 템플릿에 값 전달
    ...
```

```html
<!-- index.html 녹음 부분 뼈대 -->
<button id="rec">🎙️ 녹음 시작</button>
<p id="status"></p>
<div id="result"></div>
<script>
  let recorder, chunks = [];
  // 1) 클릭: recorder 없으면 getUserMedia → new MediaRecorder → start
  // 2) 다시 클릭: stop → onstop에서 Blob 만들고 FormData로 업로드
  // 3) 응답 data.review_url을 링크로 표시
</script>
```
</details>

---

## 6-2. (참고용, 미사용) Streamlit 기준 작업 순서

`uv add streamlit httpx` → `src/frontend/app.py`

<details><summary>💡 Hint 1</summary>

- 녹음: `st.audio_input("요청을 녹음하세요")` → 반환값을 `httpx.post(".../process", files={"file": ...})`
- 검토 페이지: `st.query_params.get("thread_id")`가 있으면 검토 화면, 없으면 녹음 화면
- 실행: `uv run streamlit run src/frontend/app.py` (FastAPI와 별도 터미널)
- 이 경우 `APP_BASE_URL`은 Streamlit 주소(예: `http://localhost:8501/?thread_id=`) 기준으로 링크를 만들어야 한다
</details>
