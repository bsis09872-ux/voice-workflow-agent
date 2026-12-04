# step 01
1. 폴더 구조 app/과 src/의 차이 (+서버 실행과 import 문 차이)
2. python-dotenv와 pydantic-settings의 차이

# 피드백 및 학습 내용 (12/3~12/4, 추후 정리)

## 환경 / 설정
- `[tool.uv] package = false`: 프로젝트를 패키지로 설치하지 않음 → src를 import 경로로 잡는 건 `--app-dir src`(또는 `cd src` 후 `-m` 실행)
- 기능 폴더 이름이 표준 라이브러리와 겹치면 안 됨: `email/` → smtplib 깨짐, `calendar/`도 위험 → `mail/`, `schedule/`
- PowerShell에서 쉼표는 배열 구분자 → `"psycopg[binary,pool]"`처럼 따옴표 필수
- 시스템 환경변수 등록 후 VS Code·터미널 완전히 재시작해야 반영
- `load_dotenv()`는 이미 있는 환경변수를 덮어쓰지 않음 (시스템 키 우선)
- LangChain은 `GOOGLE_API_KEY`, `OPENAI_API_KEY`를 자동으로 읽음 → 코드에 키 안 넘겨도 됨
- Windows 이벤트 루프: 기본 Proactor는 psycopg 비동기 불가 → Selector 루프 필요, 대신 Selector는 asyncio subprocess 불가 (ffmpeg는 `asyncio.to_thread` + `subprocess.run`)

## 모델
- GPT-6 Luna: 입력 텍스트·이미지만 (음성 X) → 음성은 Gemini 3.5 Flash-Lite, 나머지는 Luna (역할별 모델 분리)
- `reasoning_effort`는 OpenAI 추론 모델 전용 옵션 (Gemini에 넘기면 에러/무시)
- `functools.lru_cache`로 모델 객체 재사용
- Gemini 무료 티어: 입력 데이터가 Google 제품 개선에 쓰일 수 있음 → 가상 인물로 테스트 / 한도는 키가 아니라 프로젝트 단위, 태평양 시간 자정(한국 오후 5시쯤) 초기화

## LangGraph
- 체크포인터마다 보존 범위 다름: MemorySaver는 프로세스 종료 시 소멸, PostgresSaver는 DB에 남음
- HITL(interrupt)은 체크포인터가 있어야 대기 → 재개 가능
- `interrupt()`로 멈춘 노드는 재개 시 처음부터 다시 실행 → interrupt 앞에 부수 효과(LLM 호출, DB 저장) 두지 않기
- 리듀서: 순차 실행이면 리듀서 없는 키는 덮어쓰기, 병렬 노드가 같은 키를 동시에 쓰면 `InvalidUpdateError` → 리듀서 필수
- 병렬 노드 예: 한 노드에서 여러 노드로 엣지를 뻗기(fan-out) / `Send`로 개수가 정해지지 않은 작업 나누기(map-reduce)
  - 장점: 서로 독립인 작업(LLM 호출 등)을 동시에 → 전체 대기 시간 단축 / 기준별로 노드가 나뉘어 프롬프트가 단순해지고 결과 비교가 쉬움
  - 단점: 호출 횟수는 그대로라 비용·무료 한도는 똑같이 소모 (동시에 몰려서 rate limit에 더 잘 걸림) / 같은 키를 쓰면 리듀서 필수 / 결과를 모으는 합치기 노드가 추가로 필요 / 하나만 실패해도 전체 처리 방식(재시도·부분 성공)을 정해야 함 / 디버깅·로그 순서가 섞여 추적이 어려움
  - 쓸지 말지: 작업끼리 결과를 주고받지 않고, 각각이 오래 걸릴 때만 이득
- 개인화 메일 여러 통: 공지·공문처럼 내용이 같으면 템플릿 + 변수 치환(메일 머지)이 정답 (빠르고, 싸고, 항상 같은 결과). LLM/병렬은 사람마다 내용 자체가 달라야 할 때만 (각자 다른 이력·상황 반영). 섞어서 "템플릿 + 개인화 한 문단만 LLM"도 가능

## MCP 전송 방식
- stdio: 클라이언트가 서버를 자식 프로세스로 띄워 표준입출력으로 통신 (로컬 전용, Claude Desktop 설정 방식)
- SSE(구 방식): 엔드포인트 2개 — `GET /sse`(스트림 유지) + `POST /messages`(요청). 실습에서 사용
- Streamable HTTP(현재 표준): 엔드포인트 1개(`/mcp`)지만 연결이 1개라는 뜻은 아님. 요청마다 POST, 필요할 때만 스트림 응답
- "단일 엔드포인트" ≠ "단일 연결"

## 개발 습관 / 도구
- 스모크 테스트(smoke test): 본격 개발 전에 "최소한 켜지기는 하는지"만 빠르게 확인하는 테스트. 이름은 하드웨어에 전원을 넣었을 때 연기가 나는지 보던 데서 유래. 기능이 맞는지가 아니라 연결(키, 패키지, 네트워크, 모델명)이 살아 있는지 확인 → 실패하면 원인 범위가 좁아서 디버깅이 쉬움. 예: smoke_llm.py로 두 모델에 한 문장 질문
- ffmpeg: 음성 모델이 아니라 오디오·비디오 형식 변환 도구 (webm/m4a → wav). 내 PC에서 실행되며 파일을 어디로도 보내지 않음. Windows용 공식 권장 빌드는 gyan.dev이고, 그 배포 파일을 올려 두는 GitHub 저장소 이름이 codexffmpeg일 뿐 OpenAI Codex와 무관
  - 전문용어로: "ffmpeg 공식 사이트가 Windows 바이너리 배포처로 링크하는 서드파티 빌드(gyan.dev)를 winget이 GitHub Releases에서 내려받고 설치 파일 해시를 검증해 설치"
- 설치 후 명령을 못 찾으면: PATH(실행 파일을 찾는 폴더 목록)가 바뀐 건 새로 연 터미널부터 적용 → VS Code까지 완전히 재시작
- 포트 확인: `netstat -ano | findstr :5432` → 아무것도 안 나오면 비어 있음
- 음성 데이터가 밖으로 나가는 지점은 ffmpeg가 아니라 Gemini API 호출(process_audio) 한 곳 → 무료 티어 데이터 정책 때문에 가상 인물로 테스트

## 클라우드 LLM vs 로컬 LLM (음성 처리 코드 비교)
- 클라우드(이 프로젝트, 발제 기준): 음성을 모델에 직접 넣어 한 번에 전사+추출. 코드 짧음, PC 부담 없음. 대신 데이터가 외부(Google)로 나가고 API 한도·비용·네트워크 필요
```python
# langchain-google-genai, GOOGLE_API_KEY
llm = init_chat_model("gemini-3.5-flash-lite", model_provider="google_genai")
msg = HumanMessage(content=[
    {"type": "text", "text": "전사하고 수신자·제목·본문을 뽑아줘"},
    {"type": "audio", "base64": audio_b64, "mime_type": "audio/wav"},
])
result = await llm.with_structured_output(AudioExtraction).ainvoke([msg])
```
- 로컬: 음성을 바로 받는 로컬 채팅 모델이 드물어서 보통 2단계 — ① 로컬 음성 인식(STT, 예: faster-whisper)으로 텍스트 변환 ② 로컬 텍스트 모델(예: Ollama)로 추출. 데이터가 PC 밖으로 안 나가고 무료·오프라인 가능. 대신 모델 다운로드(수 GB), CPU/메모리 부담(8GB 노트북은 느림), 품질이 클라우드보다 낮을 수 있고 설치할 것이 많음
```python
# uv add faster-whisper langchain-ollama  +  Ollama 설치 후 `ollama pull qwen2.5:7b`
from faster_whisper import WhisperModel

stt = WhisperModel("small", device="cpu", compute_type="int8")
segments, _ = stt.transcribe("request.wav", language="ko")
transcript = "".join(seg.text for seg in segments)          # ① 음성 → 텍스트

llm = init_chat_model("qwen2.5:7b", model_provider="ollama")  # ② localhost:11434
result = await llm.with_structured_output(AudioExtraction).ainvoke(
    f"다음 요청에서 수신자·제목·본문을 뽑아줘:\n{transcript}"
)
```
- 핵심 차이: 클라우드는 "음성 → 모델 1번", 로컬은 "음성 → STT → 텍스트 모델" 2번. LangChain 덕분에 ② 부분은 provider만 바뀌고 코드 모양은 같음
- 이번 프로젝트는 발제 목표 1번(네이티브 오디오 입력)이 클라우드 방식이라 클라우드 사용

## 그래프 · 서브그래프 · 노드 구분
- 헷갈렸던 점: 처음에 "서브그래프를 여러 개 만들고, 그 안에서 작업별로 잘게 노드를 나누는 건가?"라고 생각함 (예: process_audio 아래에 전사/추출/초안 서브그래프가 있는 줄 앎)
- 정리
  - 노드: State를 받아 일을 하나 하고 변경값(dict)을 돌려주는 함수 하나 (예: process_audio = 모델 1번 호출로 전사+추출+초안을 한 번에)
  - 그래프: 노드들을 엣지로 연결한 전체 흐름 (StateGraph → compile)
  - 서브그래프: 컴파일된 그래프를 다른 그래프의 노드 하나로 넣은 것. "반복되거나 재사용할 만한 덩어리"만 떼어 냄
- 무조건 잘게 쪼개는 게 좋은 게 아님: 노드를 나누면 모델 호출·대기 시간·무료 한도 소모가 늘어남. 한 번에 쭉 흐르는 작업은 노드 하나로 충분
- 서브그래프로 뗄 기준: ① 루프처럼 반복되는 구간 ② 입력·출력이 분명한 구간 ③ 다른 워크플로우에서도 재사용할 구간
- 최종 반영
  - process_audio, sync_contacts, human_review, send_email은 각각 노드 1개 (발제 정의 그대로)
  - 서브그래프 후보는 critique ⇄ refine 검수 루프 하나 (quality_loop) → 기본 흐름 완성 후 리팩터링으로 분리 (리뷰 권장, 2장 6강)

## Git 설정 파일
- `.gitattributes`의 `* text=auto eol=lf`: 줄바꿈 문자 통일
  - 줄바꿈에 보이지 않는 문자가 들어가는데 OS마다 다름: Windows `CRLF`(\r\n), macOS·Linux `LF`(\n)
  - 두 기기를 오가면 내용은 같은데 줄바꿈만 달라서 Git이 모든 줄이 바뀐 것처럼 표시 → 이 설정으로 저장소에는 LF로 통일
  - `*` 모든 파일 / `text=auto` 텍스트 파일 여부는 Git이 판단(이미지 등은 건드리지 않음) / `eol=lf` 저장소 줄바꿈을 LF로
  - 주의: `lf`는 소문자 L·F (Line Feed). `if`로 오타 내면 적용 안 됨
- `.gitignore`: 커밋하지 않을 파일 목록 (`.env`, 음성 샘플, `tmp/` 업로드 파일 등). `.env.example`은 맥북에서 `.env`를 다시 만들 때 참고하도록 올려야 하므로 넣지 않음
