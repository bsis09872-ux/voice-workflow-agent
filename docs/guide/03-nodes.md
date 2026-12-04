# 03. 노드 구현 (Phase 3)

> **목표:** 노드 6개를 **그래프 없이 하나씩** 실행해 보고 결과를 확인한다.
> 노드가 쓰는 부품(Adapter, 오디오 변환, 출력 스키마, 프롬프트)을 먼저 만들고 → 노드 → 테스트 순서.
> 참고: 실습1 `infrastructure/langgraph/nodes.py`, 2장 3강(Self-Correction), 3장 3강(interrupt)

**완료 기준**
- [ ] 샘플 음성 1개로 `process_audio` → 전사·수신자·제목·본문이 구조화되어 나온다
- [ ] `sync_contacts`가 주소록에 있는 사람/없는 사람을 구분한다
- [ ] `critique_draft`가 1~5점과 피드백을 돌려준다, `refine_draft`가 고친 초안을 돌려준다
- [ ] `send_email`이 콘솔에 (주소 마스킹된) 발송 로그를 찍는다
- [ ] `human_review`는 Phase 4에서 그래프와 함께 확인 (interrupt는 그래프 안에서만 동작)

---

## 준비: 샘플 음성 3개 만들기 (가상 인물 + TTS)

**원칙 (12/4 결정)**
- 무료 티어는 입력 데이터가 Google 제품 개선에 쓰일 수 있으므로 **실제 인물·실제 주소·실제 업무 내용 금지**
- 목소리도 개인정보 → 본인 녹음 대신 **Windows 내장 TTS로 샘플 음성 생성** (오프라인, 무료, 추가 설치 없음)
- 주소록 주소는 전부 `@example.com` (RFC 2606 예약 도메인 → 실수로 발송돼도 아무에게도 안 감)
- 시연도 같은 가상 인물로, 실제 발송 테스트는 `SEND_ALLOWLIST`의 본인 주소로만

| 파일 | 대본 | 확인할 것 |
| --- | --- | --- |
| `s1_known.wav` | "김가상 팀장님께 메일 보내줘. 다음 주 수요일까지 3분기 보고서 초안을 보내 달라고 정중하게 부탁해 줘." | 주소록 매칭, 기한 추출 |
| `s2_unknown.wav` | "이테스트 님한테 메일. 주소는 test 점 lee 골뱅이 example 점 com. 회의 일정 다시 잡자고 해 줘." | 주소록에 없음 + 말로 한 주소 |
| `s3_vague.wav` | "박샘플한테 자료 좀 달라고 해" | 기한 누락 → 낮은 점수 → 보완 루프 |

<details><summary>💡 Hint 1 — TTS로 만드는 법</summary>

- Windows에는 문장을 읽어 주는 음성 엔진(`System.Speech`)이 들어 있고, 한국어 Windows에는 한국어 목소리(예: Microsoft Heami)가 기본 설치되어 있다
- **Windows PowerShell(5.1)**에서 동작한다. PowerShell 7(`pwsh`)에서는 `System.Speech`가 없을 수 있음 → 시작 메뉴의 "Windows PowerShell"로 실행
- 출력은 바로 wav 파일 → ffmpeg 변환 단계에서 16kHz 모노로 다시 맞춰짐
</details>

<details><summary>✅ Hint 3 — 생성 스크립트 (프로젝트 루트에서 Windows PowerShell)</summary>

```powershell
Add-Type -AssemblyName System.Speech
$tts = New-Object System.Speech.Synthesis.SpeechSynthesizer

# 설치된 목소리 확인 → 한국어 목소리 이름 골라서 아래에 넣기
$tts.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }
$tts.SelectVoice("Microsoft Heami Desktop")

$samples = [ordered]@{
  "s1_known"   = "김가상 팀장님께 메일 보내줘. 다음 주 수요일까지 3분기 보고서 초안을 보내 달라고 정중하게 부탁해 줘."
  "s2_unknown" = "이테스트 님한테 메일. 주소는 test 점 lee 골뱅이 example 점 com. 회의 일정 다시 잡자고 해 줘."
  "s3_vague"   = "박샘플한테 자료 좀 달라고 해"
}
New-Item -ItemType Directory -Force -Path samples | Out-Null
foreach ($name in $samples.Keys) {
  $tts.SetOutputToWaveFile("$PWD\samples\$name.wav")
  $tts.Speak($samples[$name])
}
$tts.SetOutputToDefaultAudioDevice()
$tts.Dispose()
```
생성 후 파일을 더블클릭해서 들어 보고, 영어 알파벳(test, lee)이 어색하게 읽히면 대본을 "티이에스티"처럼 바꿔 보세요.
</details>

> 화면 단계(Phase 6)의 녹음 버튼 시연 때는 본인 목소리가 들어갑니다. 짧은 가상 요청 문장만 말하면 되고, 원치 않으면 TTS 파일을 업로드하는 방식으로 시연해도 됩니다.

---

## Task 3-1. 주소록 Adapter — `mail/infrastructure/contacts/json_contact_repository.py`

<details><summary>💡 Hint 1</summary>

- Port(`ContactRepository`)의 두 메서드를 그대로 구현하면 된다. 상속은 선택 (실습1 어댑터는 Port를 상속했다).
- 이름 비교 시 공백·호칭("님", "팀장님")을 어떻게 다룰까? → 일단 **공백 제거 후 완전 일치**로 시작하고, 호칭은 프롬프트에서 "이름만 추출"하도록 막는 게 쉽다.
- 파일 경로는 `Path(__file__).parent / "contacts.json"`처럼 이 파일 기준으로 잡아야 실행 위치와 상관없다.
</details>

<details><summary>✅ Hint 3</summary>

```json
// mail/infrastructure/contacts/contacts.json  (가상 인물)
[
  {"name": "김가상", "email": "kim.virtual@example.com"},
  {"name": "박샘플", "email": "park.sample@example.com"}
]
```

```python
import json
from pathlib import Path

from mail.domain.mail import Contact
from mail.domain.service.contact_repository import ContactRepository

DEFAULT_PATH = Path(__file__).parent / "contacts.json"


def _normalize(name: str) -> str:
    return name.replace(" ", "").strip()


class JsonContactRepository(ContactRepository):
    def __init__(self, path: Path = DEFAULT_PATH):
        self._path = path

    def _load(self) -> list[dict]:
        if not self._path.exists():
            return []
        return json.loads(self._path.read_text(encoding="utf-8"))

    async def find_by_name(self, name: str) -> Contact | None:
        target = _normalize(name)
        for row in self._load():
            if _normalize(row["name"]) == target:
                return Contact(name=row["name"], email=row["email"])
        return None

    async def save(self, contact: Contact) -> None:
        rows = [r for r in self._load() if _normalize(r["name"]) != _normalize(contact.name)]
        rows.append({"name": contact.name, "email": contact.email})
        self._path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
```
</details>

---

## Task 3-2. 발송 Adapter — `mail/infrastructure/sender/console_sender.py`

<details><summary>💡 Hint 1</summary>

- 발제: "최종 이메일 정보를 콘솔에 로깅하고 발송 완료 상태 메시지를 기록"
- 로그에 주소를 그대로 찍지 말 것 → `b***@gmail.com` 처럼 마스킹 (보안 설계 포인트)
- 마스킹 함수는 SMTP 발송기에서도 쓰니 `shared/core/masking.py` 같은 공용 위치도 고려
</details>

<details><summary>✅ Hint 3</summary>

```python
from mail.domain.mail import EmailDraft, SendResult
from mail.domain.service.email_sender import EmailSender
from shared.core.logger import get_logger

logger = get_logger(__name__)


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}" if domain else "***"


class ConsoleEmailSender(EmailSender):
    async def send(self, draft: EmailDraft) -> SendResult:
        logger.info(
            "[ConsoleSender] 발송 → %s (%s)\n제목: %s\n%s",
            draft.recipient_name, mask_email(draft.recipient_email), draft.subject, draft.body,
        )
        return SendResult(success=True, message="콘솔 모드로 발송 처리되었습니다.")
```
</details>

---

## Task 3-3. 오디오 변환 — `shared/infra/audio.py`

<details><summary>💡 Hint 1</summary>

- 브라우저 녹음은 webm, Windows 녹음기는 m4a. Gemini가 확실히 받는 형식(wav/mp3)으로 바꾼다.
- 명령: `ffmpeg -y -i 입력 -ac 1 -ar 16000 출력.wav` (모노, 16kHz → 파일이 작아짐 = 토큰 절약)
- ⚠️ Windows에서 Selector 이벤트 루프를 쓰면 `asyncio.create_subprocess_exec`가 **동작하지 않는다.** → `subprocess.run`을 `asyncio.to_thread`로 감싸는 방식이 안전.
- `shutil.which("ffmpeg")`로 설치 여부를 먼저 확인하면 에러 메시지가 친절해진다.
</details>

<details><summary>✅ Hint 3</summary>

```python
import asyncio
import shutil
import subprocess
from pathlib import Path


class AudioConversionError(RuntimeError):
    pass


def _convert_sync(src: Path, dst: Path) -> Path:
    if shutil.which("ffmpeg") is None:
        raise AudioConversionError("ffmpeg가 설치되어 있지 않습니다. (winget install ffmpeg 후 터미널 재시작)")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(dst)],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise AudioConversionError(proc.stderr.decode(errors="ignore")[-500:])
    return dst


async def convert_to_wav(src: str | Path) -> Path:
    src = Path(src)
    dst = src.with_suffix(".wav")
    if src.suffix.lower() == ".wav":
        dst = src.with_name(src.stem + "_16k.wav")
    return await asyncio.to_thread(_convert_sync, src, dst)
```
</details>

---

## Task 3-4. 구조화 출력 스키마 — `mail/infrastructure/langgraph/llm_schemas.py` (새 파일)

LLM에게 "JSON으로 줘"라고 부탁하는 대신, **Pydantic 모델을 주고 그 모양으로 받는** 방식(`with_structured_output`)입니다. 발제 2번 "정형 데이터 추출"의 핵심.

<details><summary>💡 Hint 1</summary>

- 노드마다 LLM에게서 받고 싶은 모양이 다르다: 음성 분석 결과 / 검수 결과 / 보완된 초안
- `Field(description=...)`에 쓴 설명이 그대로 LLM 지시가 된다 → 한국어로 자세히
- 점수는 `Field(ge=1, le=5)`로 범위를 강제
- 발제: "수신자 식별 (이름, **언급된 이메일**)" → 말로 불러 준 주소도 받아 두기
</details>

<details><summary>✅ Hint 3</summary>

```python
from pydantic import BaseModel, Field


class AudioExtraction(BaseModel):
    transcript: str = Field(description="음성을 그대로 받아 적은 전사 원문")
    recipient_name: str = Field(description="수신자 이름만 (호칭·직함 제외, 예: '김가상')")
    mentioned_email: str | None = Field(
        default=None, description="음성에서 직접 불러 준 이메일 주소. '골뱅이'는 @, '점'은 . 으로 변환. 없으면 null"
    )
    subject: str = Field(description="비즈니스 메일 제목")
    body: str = Field(description="정중한 비즈니스 메일 본문 (인사말, 용건, 기한, 맺음말 포함)")
    deadline: str | None = Field(default=None, description="음성에서 언급된 마감 기한. 없으면 null")


class CritiqueResult(BaseModel):
    formality_ok: bool = Field(description="공손하고 격식 있는 어조인가")
    clarity_ok: bool = Field(description="요청 사항이 간결하고 명확한가")
    deadline_ok: bool = Field(description="마감 일정이 본문에 명시되어 있는가")
    score: int = Field(ge=1, le=5, description="종합 점수 1~5")
    feedback: str = Field(description="점수가 4 미만이면 무엇을 고쳐야 하는지 구체적으로")


class DraftOutput(BaseModel):
    subject: str
    body: str
```
</details>

---

## Task 3-5. 프롬프트 — `mail/infrastructure/langgraph/prompts.py`

<details><summary>💡 Hint 1</summary>

- 프롬프트를 노드 코드와 분리하는 이유: 검수 기준을 바꿀 때 이 파일만 고치면 된다 + 주말에 MCP 프롬프트로 옮기기 쉽다 (리뷰: "MCP로 프롬프트도 관리 가능")
- 검수 프롬프트에는 발제의 채점 기준을 **체크리스트로** 적는다 (LLM 채점 편차 줄이기)
- 기한이 음성에 없을 때 본문에 날짜를 지어내면 안 된다 → "모르면 [기한 확인 필요]로 표시" 같은 규칙
</details>

<details><summary>✅ Hint 3</summary>

```python
AUDIO_EXTRACTION_PROMPT = """첨부된 음성은 사용자가 비서에게 메일 작성을 요청하는 메모입니다.
1) 음성을 그대로 전사하세요.
2) 수신자 이름(호칭 제외), 음성에서 직접 불러 준 이메일 주소, 마감 기한을 추출하세요.
3) 요청 내용을 바탕으로 정중한 한국어 비즈니스 메일 제목과 본문을 작성하세요.
규칙: 음성에 없는 사실(날짜, 금액, 장소)을 지어내지 마세요. 기한이 없으면 본문에 [기한 확인 필요]라고 표시하세요."""

CRITIQUE_SYSTEM_PROMPT = """당신은 비즈니스 메일 품질 검수자입니다. 아래 기준으로 평가하세요.
- 격식: 공손한 어조, 적절한 인사말과 맺음말
- 명확성: 요청 사항이 한두 문장으로 분명한가, 불필요한 반복이 없는가
- 기한: 마감 일정이 구체적으로 명시되어 있는가 ([기한 확인 필요]는 미충족)
세 기준을 모두 만족하면 4~5점, 하나라도 부족하면 3점 이하를 주고 고칠 점을 구체적으로 쓰세요."""

REFINE_PROMPT = """다음 메일 초안을 피드백에 맞게 고쳐 주세요. 음성에 없던 사실은 추가하지 마세요.

[원래 요청(전사)]
{transcript}

[현재 초안]
제목: {subject}
{body}

[검수 피드백]
{feedback}

[사용자 추가 지시]
{review_comment}"""
```
</details>

---

## 🔁 config.py로 돌아가기

노드가 쓸 값 3개를 `Settings`에 추가하세요.

<details><summary>✅ Hint 3</summary>

```python
    # 자가 검수 루프
    CRITIQUE_PASS_SCORE: int = int(os.getenv("CRITIQUE_PASS_SCORE", "4"))
    MAX_REFINE_ITERATIONS: int = int(os.getenv("MAX_REFINE_ITERATIONS", "2"))

    # 검토 링크 (튜터 방식)
    APP_BASE_URL: str = os.getenv("APP_BASE_URL", "http://localhost:8000")
```
</details>

---

## Task 3-6. 노드 — `mail/infrastructure/langgraph/nodes.py`

### 먼저 설계 질문: 노드가 주소록·발송기를 어떻게 얻을까?

실습1 노드는 `get_llm()`을 직접 import 했습니다. 그런데 주소록·발송기까지 노드 파일에서 직접 import 하면 **Port를 만든 의미가 사라집니다** (ConsoleSender가 박혀 버림).

<details><summary>💡 Hint 1</summary>

- 노드는 "State를 받아 dict를 돌려주는 함수"면 된다. **클래스의 메서드**도 함수처럼 `add_node`에 넘길 수 있다.
- 클래스 생성자에서 Port 구현체를 받아 두고, 메서드(노드)에서 `self._sender`로 쓰면 → wiring에서 주입 가능
- 리뷰 권장: 비동기. LLM 호출은 `await llm.ainvoke(...)`
</details>

<details><summary>🧩 Hint 2</summary>

```python
class MailNodes:
    def __init__(self, contact_repo: ContactRepository, sender: EmailSender): ...

    async def process_audio(self, state: VoiceMailState) -> dict: ...
    async def sync_contacts(self, state: VoiceMailState) -> dict: ...
    async def critique_draft(self, state: VoiceMailState) -> dict: ...
    async def refine_draft(self, state: VoiceMailState) -> dict: ...
    def human_review(self, state: VoiceMailState) -> dict: ...
    async def send_email(self, state: VoiceMailState) -> dict: ...
```
</details>

아래는 노드별로 하나씩 만들고 **바로 Task 3-7 스크립트로 확인**하세요.

### ① process_audio

<details><summary>💡 Hint 1</summary>

- 멀티모달 메시지 = `HumanMessage(content=[텍스트 블록, 오디오 블록])`
- 오디오 블록에는 파일 바이트를 **base64 문자열**로 넣는다. 검색어: `langchain multimodal audio content block`
- `get_llm(ModelRole.AUDIO).with_structured_output(AudioExtraction)` → 결과가 `AudioExtraction` 객체로 나온다
- 이 노드가 State 초기값(반복 횟수 0, 상태 DRAFTING)도 정해 두면 편하다
</details>

<details><summary>✅ Hint 3</summary>

```python
import base64
from pathlib import Path

from langchain_core.messages import HumanMessage

async def process_audio(self, state: VoiceMailState) -> dict:
    audio_b64 = base64.b64encode(Path(state["audio_path"]).read_bytes()).decode()
    message = HumanMessage(content=[
        {"type": "text", "text": AUDIO_EXTRACTION_PROMPT},
        {"type": "audio", "base64": audio_b64, "mime_type": "audio/wav"},
    ])
    llm = get_llm(ModelRole.AUDIO).with_structured_output(AudioExtraction)
    result: AudioExtraction = await llm.ainvoke([message])

    return {
        "transcript": result.transcript,
        "recipient_name": result.recipient_name,
        "recipient_email": result.mentioned_email,
        "subject": result.subject,
        "body": result.body,
        "deadline": result.deadline,
        "iteration_count": 0,
        "status": MailStatus.DRAFTING,
    }
```
> 오디오 블록 형식 에러가 나면 구버전 형식 `{"type": "media", "data": audio_b64, "mime_type": "audio/wav"}`로 바꿔 보세요. (설치된 `langchain-google-genai` 버전에 따라 다름)
</details>

### ② sync_contacts

<details><summary>💡 Hint 1</summary>

- 주소록에 있으면 → 그 주소 + `email_verified=True`
- 없는데 음성에서 주소를 불러 줬으면 → 그 주소 + `email_verified=False` (사람이 검토 화면에서 확정해야 함)
- 발제는 "자동 등록"이지만, 우리는 **확인 전엔 등록하지 않는다** → 등록은 발송 성공 후 send_email에서
- 주소 형식 검사: 간단한 정규식 `^[^@\s]+@[^@\s]+\.[^@\s]+$`
</details>

<details><summary>✅ Hint 3</summary>

```python
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

async def sync_contacts(self, state: VoiceMailState) -> dict:
    contact = await self._contacts.find_by_name(state["recipient_name"])
    if contact:
        return {"recipient_email": contact.email, "email_verified": True}

    mentioned = state.get("recipient_email")
    if mentioned and EMAIL_RE.match(mentioned):
        return {"recipient_email": mentioned, "email_verified": False}
    return {"recipient_email": None, "email_verified": False}
```
</details>

### ③ critique_draft

<details><summary>💡 Hint 1</summary>

- 텍스트 모델(Luna) + `CritiqueResult` 구조화 출력
- 피드백은 `feedback_history`에 **리스트로** 돌려주면 리듀서가 누적해 준다 → `[f"[{n}회차 {score}점] {feedback}"]`
</details>

<details><summary>✅ Hint 3</summary>

```python
from langchain_core.messages import HumanMessage, SystemMessage

async def critique_draft(self, state: VoiceMailState) -> dict:
    llm = get_llm(ModelRole.TEXT).with_structured_output(CritiqueResult)
    result: CritiqueResult = await llm.ainvoke([
        SystemMessage(content=CRITIQUE_SYSTEM_PROMPT),
        HumanMessage(content=f"제목: {state['subject']}\n\n{state['body']}"),
    ])
    n = state.get("iteration_count", 0)
    return {
        "quality_score": result.score,
        "feedback_history": [f"[{n}회차 {result.score}점] {result.feedback}"],
    }
```
</details>

### ④ refine_draft

<details><summary>💡 Hint 1</summary>

- 이 노드는 두 경우에 불린다: 자가 검수 점수 미달 / 사람이 REVISE를 누름 → 둘 다 프롬프트에 넣기
- 발제: "피드백을 반영해 다시 작성하고 `iteration_count`를 1 증가"
- 사람 지시(`review_comment`)는 한 번 쓰고 나면 비워 두기 (다음 루프에 또 들어가지 않게)
</details>

<details><summary>✅ Hint 3</summary>

```python
async def refine_draft(self, state: VoiceMailState) -> dict:
    history = state.get("feedback_history") or []
    prompt = REFINE_PROMPT.format(
        transcript=state.get("transcript", ""),
        subject=state["subject"],
        body=state["body"],
        feedback=history[-1] if history else "없음",
        review_comment=state.get("review_comment") or "없음",
    )
    llm = get_llm(ModelRole.TEXT).with_structured_output(DraftOutput)
    result: DraftOutput = await llm.ainvoke(prompt)
    return {
        "subject": result.subject,
        "body": result.body,
        "iteration_count": state.get("iteration_count", 0) + 1,
        "review_comment": None,
    }
```
</details>

### ⑤ human_review — 사람 승인 대기 (실습1 `human_approval_node` 패턴)

<details><summary>💡 Hint 1</summary>

- `interrupt(payload)`: 여기서 그래프가 멈추고 payload가 바깥(엔진)으로 나간다. 나중에 `Command(resume=값)`으로 재개하면 `interrupt()`의 **반환값**이 그 값이 된다.
- 3장 3강의 `interrupt_before`와 무엇이 다를까? (노드 **안에서** 멈추고, 재개 값으로 사람의 결정을 받을 수 있음)
- ⚠️ 재개되면 이 노드는 **처음부터 다시 실행**된다. 그래서 `interrupt()` 앞에는 LLM 호출·DB 저장 같은 부수 효과를 두지 않는다.
- 라우터가 "사람이 뭘 눌렀는지" 알아야 한다 → State에 `review_action` 필드가 필요
</details>

> 🔁 **state.py로 돌아가기:** `review_action: str | None` 필드를 추가하세요.

<details><summary>✅ Hint 3</summary>

```python
from langgraph.types import interrupt

def human_review(self, state: VoiceMailState) -> dict:
    decision: dict = interrupt({
        "task": "MAIL_REVIEW_REQUIRED",
        "recipient_name": state.get("recipient_name"),
        "recipient_email": state.get("recipient_email"),
        "email_verified": state.get("email_verified", False),
        "subject": state.get("subject"),
        "body": state.get("body"),
        "quality_score": state.get("quality_score"),
        "feedback_history": state.get("feedback_history", []),
    })

    action = decision.get("action")
    if action == ReviewAction.APPROVE:
        updates: dict = {"review_action": action}
        if decision.get("subject"):
            updates["subject"] = decision["subject"]
        if decision.get("body"):
            updates["body"] = decision["body"]
        if decision.get("recipient_email"):
            updates["recipient_email"] = decision["recipient_email"]
            updates["email_verified"] = True  # 사람이 직접 확정
        return updates

    if action == ReviewAction.REVISE:
        return {"review_action": action, "review_comment": decision.get("comment")}

    return {
        "review_action": ReviewAction.REJECT,
        "status": MailStatus.REJECTED,
        "result_message": decision.get("comment") or "사용자가 발송을 취소했습니다.",
    }
```
</details>

### ⑥ send_email

<details><summary>💡 Hint 1</summary>

- **마지막 안전장치:** 주소가 확인되지 않았으면 승인됐더라도 보내지 않는다 (보안 설계 → 발표 포인트)
- `self._sender.send(EmailDraft(...))` — 어떤 발송기인지 노드는 모른다
- 발송 성공 후에야 새 연락처를 주소록에 저장
</details>

<details><summary>✅ Hint 3</summary>

```python
async def send_email(self, state: VoiceMailState) -> dict:
    email = state.get("recipient_email")
    if not email or not state.get("email_verified"):
        return {"status": MailStatus.FAILED, "result_message": "확인되지 않은 주소라 발송하지 않았습니다."}

    draft = EmailDraft(
        recipient_name=state["recipient_name"],
        recipient_email=email,
        subject=state["subject"],
        body=state["body"],
    )
    result = await self._sender.send(draft)
    if result.success:
        await self._contacts.save(Contact(name=draft.recipient_name, email=email))
    return {
        "status": MailStatus.SENT if result.success else MailStatus.FAILED,
        "result_message": result.message,
    }
```
</details>

---

## Task 3-7. `scripts/try_nodes.py` — 노드 단독 실행

<details><summary>💡 Hint 1</summary>

- 그래프 없이 `MailNodes`를 직접 만들고, 가짜 State(dict)를 넣어 메서드를 `await`로 호출
- 노드가 돌려준 dict를 State에 **합쳐 가며**(`state |= result`) 다음 노드로 넘기면 그래프 흐름을 손으로 흉내 낼 수 있다
- `human_review`는 그래프 밖에서 호출하면 에러가 난다 → 건너뛰기
- 무료 한도 절약: `process_audio` 결과를 한 번 `json`으로 저장해 두고, 이후 테스트는 저장된 결과로 시작
</details>

<details><summary>✅ Hint 3</summary>

```python
# 실행: cd src → uv run python -m scripts.try_nodes ../samples/s1_known.wav
import asyncio
import json
import sys

from mail.infrastructure.contacts.json_contact_repository import JsonContactRepository
from mail.infrastructure.langgraph.nodes import MailNodes
from mail.infrastructure.sender.console_sender import ConsoleEmailSender
from shared.infra.audio import convert_to_wav


async def main(src: str) -> None:
    nodes = MailNodes(JsonContactRepository(), ConsoleEmailSender())
    state: dict = {"audio_path": str(await convert_to_wav(src))}

    for step in (nodes.process_audio, nodes.sync_contacts, nodes.critique_draft):
        result = await step(state)
        print(f"\n=== {step.__name__} ===\n{json.dumps(result, ensure_ascii=False, indent=2)}")
        state |= result

    if state["quality_score"] < 4:
        state |= await nodes.refine_draft(state)
        print("\n=== refine_draft ===\n", state["subject"], "\n", state["body"])

    state["email_verified"] = True  # 테스트용: 사람이 확정했다고 가정
    print(await nodes.send_email(state))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
```
> `feedback_history`는 그래프 밖에서는 리듀서가 안 돌아서 덮어써집니다. 리듀서 동작은 Phase 4에서 확인하세요.
</details>

📝 **TIL 거리:** `with_structured_output`, 멀티모달 content block, `interrupt()` 재실행 특성, 클래스 메서드를 노드로 쓰는 DI
