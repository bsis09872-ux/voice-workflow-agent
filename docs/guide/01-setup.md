# 01. 기본 세팅 (Phase 1)

> **목표:** 서버를 켜면 Postgres에 체크포인트 테이블이 생기고, 두 모델(Gemini Flash-Lite, GPT-6 Luna)이 응답한다.
> **원칙:** 리뷰 조언대로 **실습1(스마트 여행 플래너) 코드를 따라** 만들고, 우리 상황에 맞는 부분만 바꾼다.

**완료 기준**
- [ ] `uv run python -m scripts.smoke_llm` → 두 모델 답변 출력
- [ ] `docker compose ps` → postgres `running`
- [ ] `uvicorn` 실행 로그에 `[DB] PostgresSaver 테이블 마이그레이션 완료`
- [ ] `http://localhost:8000/docs` 접속

---

## Task 1-1. 환경 파일 정리

**만들 것:** `.env`, `.env.example`, `.gitignore`, `.gitattributes`

- API 키(`GOOGLE_API_KEY`, `OPENAI_API_KEY`)는 **시스템 환경변수**에 있으므로 `.env`에 넣지 않는다.
- `load_dotenv()`는 기본적으로 **이미 있는 환경변수를 덮어쓰지 않는다.** 그래서 시스템 키와 충돌하지 않는다.

<details><summary>💡 Hint 1</summary>

- 실습1 `.env`에서 우리에게 필요 없는 항목: `REMOTE_MCP_SSE_URL`(주말에 다시), `LANGFUSE_*`(선택), `EMBEDDING_MODEL`
- 우리에게 새로 필요한 항목: 역할별 모델(음성/텍스트), 발송 모드, 발송 허용 목록, 검수 기준
- `.gitignore`에 `.env`가 이미 있는지, `samples/` 녹음 원본은 어떻게 할지 생각해 보기
</details>

<details><summary>🧩 Hint 2</summary>

`.env`에 들어갈 키 이름 목록:
```txt
AUDIO_PROVIDER / AUDIO_MODEL
TEXT_PROVIDER / TEXT_MODEL / TEXT_REASONING_EFFORT
DATABASE_URL
SEND_MODE / SEND_ALLOWLIST
LOGGING_MODE / LOGGER_NAME
```
</details>

<details><summary>✅ Hint 3</summary>

```txt
# .env  (.env.example에는 같은 키를 값 없이 또는 기본값으로)
# 음성 분석 모델 (음성 입력 필수 → Gemini)
# 12/4 확정: 음성 = gemini-3.5-flash-lite (튜터 가이드), 텍스트 = gpt-6-luna
AUDIO_PROVIDER=google_genai
AUDIO_MODEL=gemini-3.5-flash-lite

# 검수·보완 모델 (텍스트 전용 → Luna)
TEXT_PROVIDER=openai
TEXT_MODEL=gpt-6-luna
TEXT_REASONING_EFFORT=low

# Postgres (docker-compose.yml 값과 맞추기)
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/voicemail_db

# 발송
SEND_MODE=console
SEND_ALLOWLIST=본인주소@gmail.com

# 로거
LOGGING_MODE=debug
LOGGER_NAME=voice-mail-api
```

```txt
# .gitattributes
* text=auto eol=lf
```

```txt
# .gitignore 에 추가
.env
samples/*.webm
samples/*.wav
```
</details>

---

## Task 1-2. `shared/core/config.py`

<details><summary>💡 Hint 1</summary>

- 실습1 `config.py`는 `os.getenv("키", "기본값")`을 클래스 속성으로 모아 두고, 파일 맨 아래에서 `settings = Settings()`로 하나만 만들어 공유한다.
- 실습1의 `API_KEY`는 왜 빼야 할까? (모델이 2개, 키도 2개. 각 패키지가 자기 키 이름을 자동으로 읽는다.)
- `SEND_ALLOWLIST`는 쉼표로 구분된 문자열 → 리스트로 바꿔 두면 쓰기 편하다.
</details>

<details><summary>🧩 Hint 2</summary>

```python
import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    # 음성 분석 모델
    AUDIO_PROVIDER: str = ...
    AUDIO_MODEL: str = ...
    # 텍스트 모델
    TEXT_PROVIDER: str = ...
    TEXT_MODEL: str = ...
    TEXT_REASONING_EFFORT: str = ...
    # DB
    DATABASE_URL: str = ...
    # 발송
    SEND_MODE: str = ...
    SEND_ALLOWLIST: list[str] = ...

settings = Settings()
```
</details>

<details><summary>✅ Hint 3</summary>

```python
import os
from dotenv import load_dotenv

load_dotenv()


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings:
    # 음성 분석 모델 (Gemini: 음성 입력 지원)
    AUDIO_PROVIDER: str = os.getenv("AUDIO_PROVIDER", "google_genai")
    AUDIO_MODEL: str = os.getenv("AUDIO_MODEL", "gemini-3.5-flash-lite")

    # 텍스트 모델 (검수·보완)
    TEXT_PROVIDER: str = os.getenv("TEXT_PROVIDER", "openai")
    TEXT_MODEL: str = os.getenv("TEXT_MODEL", "gpt-6-luna")
    TEXT_REASONING_EFFORT: str = os.getenv("TEXT_REASONING_EFFORT", "low")

    # PostgreSQL
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@localhost:5432/voicemail_db",
    )

    # 발송
    SEND_MODE: str = os.getenv("SEND_MODE", "console")
    SEND_ALLOWLIST: list[str] = _split_csv(os.getenv("SEND_ALLOWLIST", ""))


settings = Settings()
```
</details>

> 🔁 Phase 3에서 다시 와서 `CRITIQUE_PASS_SCORE`, `MAX_REFINE_ITERATIONS`, `APP_BASE_URL`을 추가합니다.

---

## Task 1-3. `shared/core/logger.py`

실습1 코드를 **그대로** 가져옵니다. 기본 로거 이름만 `voice-mail-api`로 바꾸세요.

<details><summary>💡 Hint 1</summary>

`logging.basicConfig(..., force=True)`의 `force=True`는 왜 필요할까? (uvicorn이 먼저 로깅 설정을 해 두기 때문)
</details>

---

## Task 1-4. `shared/infra/llm.py` — 역할별 모델 팩토리

<details><summary>💡 Hint 1</summary>

- 실습1은 `get_llm()` 하나로 모델 하나만 만든다. 우리는 **역할(음성/텍스트)을 인자로** 받아야 한다.
- `reasoning_effort`는 OpenAI 전용 옵션. Gemini에 넘기면 에러가 나거나 무시된다. → **provider가 openai일 때만** 넣기.
- 같은 모델 객체를 노드가 실행될 때마다 새로 만들 필요는 없다. 검색어: `functools.lru_cache`
- `api_key`는 넘기지 않는다 (시스템 환경변수 자동 사용).
</details>

<details><summary>🧩 Hint 2</summary>

```python
from enum import StrEnum
from functools import lru_cache

class ModelRole(StrEnum):
    AUDIO = "audio"
    TEXT = "text"

@lru_cache
def get_llm(role: ModelRole = ModelRole.TEXT) -> BaseChatModel:
    # 1) role → (provider, model) 고르기
    # 2) provider == "openai" 이면 reasoning_effort 옵션 추가
    # 3) init_chat_model(model=..., model_provider=..., **옵션)
    ...
```
</details>

<details><summary>✅ Hint 3</summary>

```python
from enum import StrEnum
from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from shared.core.config import settings


class ModelRole(StrEnum):
    AUDIO = "audio"  # 음성 입력이 필요한 노드
    TEXT = "text"    # 텍스트만 다루는 노드


@lru_cache
def get_llm(role: ModelRole = ModelRole.TEXT) -> BaseChatModel:
    if role is ModelRole.AUDIO:
        provider, model = settings.AUDIO_PROVIDER, settings.AUDIO_MODEL
    else:
        provider, model = settings.TEXT_PROVIDER, settings.TEXT_MODEL

    options: dict = {}
    if provider == "openai":
        # 추론 모델은 temperature 대신 reasoning_effort 사용 (실습1 설명 참고)
        options["reasoning_effort"] = settings.TEXT_REASONING_EFFORT

    return init_chat_model(model=model, model_provider=provider, **options)
```
</details>

---

## Task 1-5. `scripts/smoke_llm.py` — 모델 연결 확인

<details><summary>💡 Hint 1</summary>

- `src/` 안에서 `uv run python -m scripts.smoke_llm`으로 실행해야 `from shared...` import가 된다.
- 두 역할 모두 `"한 문장으로 자기소개해줘"`를 보내 보고 `.content`를 출력.
- Gemini 응답의 `.content`가 문자열이 아니라 **리스트**로 올 수도 있다. 실습1 `engine.py`의 `_extract_text_content`가 그걸 처리하는 함수다.
</details>

<details><summary>✅ Hint 3</summary>

```python
from shared.infra.llm import ModelRole, get_llm

for role in ModelRole:
    llm = get_llm(role)
    res = llm.invoke("한 문장으로 자기소개해줘")
    print(f"[{role}] {res.content}")
```
</details>

**자주 나는 에러**
| 증상 | 원인 |
| --- | --- |
| `API key not found` | VS Code/터미널을 환경변수 등록 전부터 켜 둠 → 완전히 껐다 켜기 |
| `ModuleNotFoundError: shared` | 루트에서 실행함 → `cd src` 후 `-m`으로 실행 |
| `Unsupported parameter: reasoning_effort` | Gemini에 OpenAI 옵션이 넘어감 → provider 조건 확인 |

---

## Task 1-6. `docker-compose.yml` — Postgres

<details><summary>💡 Hint 1</summary>

- 필요한 것: 이미지(`postgres:16`), 사용자/비밀번호/DB 이름 환경변수, 포트, 데이터 유지용 볼륨
- **레노버에 Postgres를 직접 설치해 둔 적이 있다면** 5432 포트가 이미 사용 중이다. 실습 공통 Langfuse 교안도 이 충돌을 다룬다. → `5433:5432`로 바꾸고 `DATABASE_URL`도 5433으로.
- 확인: `netstat -ano | findstr 5432`
</details>

<details><summary>✅ Hint 3</summary>

```yaml
services:
  postgres:
    image: postgres:16
    container_name: voicemail-postgres
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: voicemail_db
    ports:
      - "5432:5432"   # 로컬 Postgres와 충돌하면 "5433:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

volumes:
  pgdata:
```
</details>

---

## Task 1-7. `shared/infra/database.py`

실습1 `DatabaseManager`를 **그대로** 가져옵니다. 처음부터 비동기(`AsyncConnectionPool`, `AsyncPostgresSaver`)입니다 — 리뷰에서 권장한 "병목 방지용 비동기"가 바로 이것.

<details><summary>💡 Hint 1</summary>

- `postgresql+psycopg://`는 SQLAlchemy식 표기. psycopg는 `postgresql://`만 알아서 `.replace()`로 바꾼다.
- `saver.setup()`이 하는 일: `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` 테이블 생성 (3장 2강)
- `kwargs={"autocommit": True}`가 왜 필요한지 3장 2강에서 다시 보기
- **체크포인터마다 보존 범위가 다르다:** `MemorySaver`(InMemorySaver)는 프로세스가 끝나면 사라지고, SQLite·Postgres 기반 saver는 파일/DB에 남는다. "체크포인터를 붙였다 = 영구 저장"이 아니다. 우리가 Postgres를 고른 이유가 이것.
</details>

<details><summary>⚠️ Windows 전용 함정 (서버 기동 시 이 에러가 나면)</summary>

```txt
Psycopg cannot use the 'ProactorEventLoop' to run in async mode
```

Windows 기본 이벤트 루프(Proactor)는 psycopg 비동기와 맞지 않습니다.

1. 먼저 `--reload`를 붙여 실행해 보세요. uvicorn이 reload 모드에서는 다른 루프를 쓰는 경우가 있어 문제가 안 날 수 있습니다.
2. 그래도 나면 루트 대신 `src/run.py`를 만들어 Selector 루프로 띄웁니다 (reload는 안 됨):

```python
# src/run.py   실행: cd src → uv run python run.py
import asyncio
import sys

import uvicorn

if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config("main:app", port=8000))
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(server.serve(), loop_factory=loop_factory)
```

DB를 쓰는 테스트 스크립트도 `asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)`처럼 실행하세요.
</details>

---

## Task 1-8. `shared/core/schemas.py`, `exceptions.py`, `exception_handlers.py`

실습1 코드를 **그대로** 가져옵니다. 이 세 파일은 도메인과 무관한 공통 코드라 수정할 게 없습니다.

<details><summary>💡 Hint 1</summary>

- `APIResponse[T]`: 모든 API 응답 모양을 `{success, code, message, errors, data, responded_at}`로 통일
- 이후 우리 도메인 예외(예: 승인 대기 중이 아닌 세션)는 `BadRequestException`, `NotFoundException`을 쓰면 된다.
</details>

---

## Task 1-9. `wiring/__init__.py` → `main.py` — 서버 첫 기동

⚠️ 지금 `wiring/` 안에 `init.py`와 `__init__.py`가 둘 다 있습니다. 실습1은 **`__init__.py`** 안에 `init_infrastructure` 등을 둡니다. `init.py`는 지우거나 비워 두고 `__init__.py`에 작성하세요.

<details><summary>💡 Hint 1</summary>

- 지금은 도메인 라우터가 없으니 `wire_dependencies`는 비워 두고(🔁 Phase 5에서 채움), DB 초기화/종료만 연결
- `lifespan`: 서버가 켜질 때 `yield` 앞, 꺼질 때 `yield` 뒤
- 동작 확인용 `GET /health` 하나 만들어 두면 편하다
</details>

<details><summary>✅ Hint 3</summary>

```python
# src/wiring/__init__.py
from fastapi import FastAPI

from shared.infra.database import db_manager


async def init_infrastructure() -> None:
    await db_manager.initialize()


async def shutdown_infrastructure() -> None:
    await db_manager.close()


def wire_dependencies(app: FastAPI) -> None:
    # Phase 5에서 wire_mail_dependencies(app) 추가
    pass


__all__ = ["init_infrastructure", "shutdown_infrastructure", "wire_dependencies"]
```

```python
# src/main.py
from contextlib import asynccontextmanager

from fastapi import FastAPI

from shared.core.exception_handlers import register_exception_handlers
from shared.core.logger import get_logger
from wiring import init_infrastructure, shutdown_infrastructure, wire_dependencies

logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("애플리케이션 시작: 인프라 초기화")
    await init_infrastructure()
    yield
    logger.info("애플리케이션 종료: 리소스 해제")
    await shutdown_infrastructure()


app = FastAPI(title="Voice Workflow Agent", version="0.1.0", lifespan=lifespan)
register_exception_handlers(app)
wire_dependencies(app)


@app.get("/health")
async def health():
    return {"status": "ok"}
```
</details>

**확인:** 서버를 껐다 켜도 테이블이 그대로인지 확인해 보세요 (MemorySaver와의 차이 = 리뷰 메모 1번).
```powershell
docker exec -it voicemail-postgres psql -U postgres -d voicemail_db -c "\dt"
```

📝 **TIL 거리:** MemorySaver vs PostgresSaver, `lru_cache`, Proactor/Selector 이벤트 루프
