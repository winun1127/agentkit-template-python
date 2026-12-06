<p align="center">
  <img src="./assets/logo.svg" width="120" alt="AgentKit logo" />
</p>

<h1 align="center">AgentKit Template (Python)</h1>

<p align="center">
  하나의 Python core로 CLI · Local MCP · Remote MCP · Skill을 동시에 제공하는 AI Agent용 패키지 템플릿.
</p>

> **Prompt:** "AgentKit으로 'hello'를 echo 해줘."
>
> **Agent:** `agentkit` MCP 서버의 `echo` 툴을 `{ "message": "hello" }`로 호출. MCP가 없으면 Skill 안내에 따라 `agentkit --json echo "hello"` CLI로 fallback.

Node 버전 [agentkit-template](https://github.com/winun1127/agentkit-template)과 구조·규약을 1:1로 맞춘 Python 버전입니다. 툴링은 **uv + ruff + pyright(strict) + pytest**, MCP는 공식 Python SDK **mcp 2.x**(`MCPServer`)를 씁니다. 예제 operation(`echo`)은 [httpbin](https://httpbin.org)의 `/anything`을 호출하므로 아무 API 키 문자열로도 end-to-end 동작을 확인할 수 있습니다.

## Quick Start

```bash
# 1. 템플릿으로 새 레포 생성
gh repo create my-tool --private --template winun1127/agentkit-template-python --clone
cd my-tool

# 2. placeholder 일괄 변경 (ruff format + uv lock까지 자동)
uv run scripts/rename.py --name my-tool --display MyTool --dry-run   # 미리보기
uv run scripts/rename.py --name my-tool --display MyTool

# 3. 검증
uv sync
uv run scripts/check.py
uv run my-tool init --api-key test-key
uv run my-tool --json echo "hello"
```

`rename.py`가 바꾸는 것:

| Placeholder | 치환 대상                    | 예시 (`--name my-tool`)              |
| ----------- | ---------------------------- | ------------------------------------ |
| `AgentKit`  | `--display` (기본: PascalCase) | `MyTool`                           |
| `Agentkit`  | 클래스 이름 (`AgentkitError`)  | `MyToolError`                      |
| `AGENTKIT`  | 환경변수 prefix              | `MY_TOOL_API_KEY`                    |
| `agentkit_` | 모듈 이름 (`agentkit_core`)    | `my_tool_core`                     |
| `agentkit`  | 배포 이름 · 명령어 · 경로     | `my-tool`, `my-tool-mcp`, `skills/my-tool` |

## 구조

```text
packages/core      agentkit-core        공유 pydantic 모델 · operation · error · http helper
packages/cli       agentkit             Typer CLI (command: agentkit)
packages/mcp       agentkit-mcp         MCP stdio 서버 (command: agentkit-mcp)
apps/remote-mcp    agentkit-remote-mcp  Starlette + Streamable HTTP MCP + Clerk OAuth (배포용, PyPI 업로드 차단)
skills/agentkit    에이전트용 SKILL.md (MCP 우선, CLI fallback)
scripts/           rename.py · check.py
CLAUDE.md          이 레포에서 작업하는 코딩 에이전트용 규칙
```

```mermaid
flowchart TD
    CLI["agentkit<br/>(CLI)"] --> CORE["agentkit-core"]
    MCP["agentkit-mcp<br/>(local MCP)"] --> CORE
    REMOTE["agentkit-remote-mcp<br/>(remote MCP)"] --> CORE
    SKILL["skills/agentkit<br/>(instructions only)"] -.-> CLI
    SKILL -.-> MCP
```

각 패키지는 `src/` 레이아웃이고 `uv_build`로 빌드합니다. 워크스페이스 안에서는 `[tool.uv.sources] agentkit-core = { workspace = true }`로 core를 editable로 참조하므로, Node 버전의 `source` 조건처럼 **빌드 없이** 최신 소스로 실행·테스트됩니다.

### Core 규약

- **operation 시그니처:** `async def op(input: <Op>Input | dict, context: AgentkitContext) -> <Op>Output`
  - `input`: 에이전트/사용자가 주는 값 → MCP tool 파라미터로 노출
  - `context`: `api_key`, `base_url`, `http_client` — credential과 설정. 절대 tool 파라미터에 넣지 않음
- **operation당 모델 4개** (`schemas.py`): `<Op>Input`, `<Op>Request`, `<Op>Response`, `<Op>Output`
- **에러:** `AgentkitError(code, message)` — `MISSING_CREDENTIALS` · `INVALID_INPUT` · `UPSTREAM_ERROR` · `UNEXPECTED_RESPONSE`. adapter는 `format_error()`로 출력, MCP에서는 `ToolError`로 변환
- **HTTP:** `request_json()`이 Bearer 인증, 비-2xx 처리, 응답 pydantic 검증 담당
- **테스트:** `httpx.MockTransport`를 `context.http_client`로 주입해 네트워크 없이 테스트
- core에는 `print`, `os.environ`, `sys.exit`, Typer/MCP SDK import 금지

### Credential 경로

| Interface  | 출처                                                                                        |
| ---------- | ------------------------------------------------------------------------------------------- |
| CLI        | `AGENTKIT_API_KEY` env → `~/.config/agentkit/config.json` (`agentkit init`, mode `0600`)      |
| Local MCP  | MCP 클라이언트 설정의 `env` 블록 (`AGENTKIT_API_KEY`)                                       |
| Remote MCP | 요청 URL path (`/{api_key}/mcp`), Clerk OAuth로 보호, 툴에는 `request.state`로 전달          |

## 새 Operation 추가하기

1. `packages/core/src/agentkit_core/schemas.py` — 모델 4종
2. `operations.py` — 함수 추가, `__init__.py`에서 export
3. `packages/core/tests/` — `MockTransport`로 성공/에러 케이스
4. `packages/cli/src/agentkit_cli/main.py` — command 추가
5. `packages/mcp/.../server.py`, `apps/remote-mcp/.../app.py` — `@mcp.tool` 추가 (파라미터는 `<Op>Input` 필드와 동일하게, 반환은 `<Op>Output`)
6. `skills/agentkit/SKILL.md` — operation 섹션
7. README 사용 예시 갱신

등록은 explicit하게 유지합니다(Node 버전·SendKit과 동일).

## 로컬 실행

```bash
uv sync
```

**CLI** (전역 옵션 `--json`은 command 앞에)

```bash
uv run agentkit init --api-key "<api-key>"
uv run agentkit echo "Hello from AgentKit"
uv run agentkit --json echo "Hello from AgentKit"
```

**Local MCP** — `.mcp.json.example`을 `.mcp.json`으로 복사하고 키를 채우면 Claude Code 등에서 바로 연결됩니다.

```bash
AGENTKIT_API_KEY="<api-key>" uv run agentkit-mcp
```

PyPI 배포 후 클라이언트 설정:

```json
{
  "mcpServers": {
    "agentkit": {
      "command": "uvx",
      "args": ["agentkit-mcp"],
      "env": { "AGENTKIT_API_KEY": "<api-key>" }
    }
  }
}
```

**Remote MCP**

```bash
CLERK_PUBLISHABLE_KEY="<pk>" CLERK_SECRET_KEY="<sk>" uv run agentkit-remote-mcp
```

- `GET /health` — 헬스체크
- `GET /.well-known/oauth-protected-resource/{api_key}/mcp` — RFC 9728 메타데이터 (`@clerk/mcp-tools`와 같은 형식)
- `POST /{api_key}/mcp` — Clerk OAuth로 보호되는 stateless MCP endpoint (`GET`/`DELETE`는 405)
- 프록시 뒤에서는 `X-Forwarded-Proto`(uvicorn)와 `X-Forwarded-Host`(미들웨어)를 반영합니다.

Clerk 토큰 검증 (`clerk.py`, `@clerk/backend`와 같은 방식):

- **JWT 토큰** (header `typ: at+jwt`) → Clerk 인스턴스 JWKS로 서명·`iss`·`exp` 로컬 검증
- **Opaque 토큰** (`oat_…`) → Clerk Backend API `POST /v1/oauth_applications/access_tokens/verify`
- `ClerkTokenVerifier`는 MCP SDK의 `TokenVerifier` 프로토콜을 구현하므로, path에 키를 넣는 방식을 버리면 `MCPServer(token_verifier=..., auth=AuthSettings(...))`에 그대로 쓸 수 있습니다.

Remote MCP가 필요 없다면 `apps/remote-mcp`를 지우고 루트 `pyproject.toml`의 의존성/소스에서 `agentkit-remote-mcp`를 빼면 됩니다.

**Skill** — `skills/agentkit`를 `~/.claude/skills/` (또는 프로젝트 `.claude/skills/`)에 복사하면 됩니다.

## 검증

```bash
uv run scripts/check.py      # ruff format --check + ruff check + pyright + pytest
uv build --all-packages      # dist/에 wheel + sdist
```

CI(`.github/workflows/ci.yml`)는 Python 3.11 / 3.12 / 3.13에서 위 명령을 실행합니다.

## PyPI 배포

의존 순서대로 배포합니다: **core → cli → mcp**. (`agentkit-remote-mcp`는 `Private :: Do Not Upload` classifier로 업로드가 막혀 있습니다.)

```bash
# 1. 버전 올리기 — 각 packages/*/pyproject.toml의 version
#    core를 바꿨다면 cli·mcp의 "agentkit-core>=X.Y.Z" 하한도 함께 올리기
uv version --bump minor --package agentkit-core

# 2. 확인
uv run scripts/check.py

# 3. 빌드 & 업로드 (PyPI token은 UV_PUBLISH_TOKEN 또는 trusted publishing)
uv build --package agentkit-core && uv publish dist/agentkit_core-*
uv build --package agentkit && uv publish dist/agentkit-*
uv build --package agentkit-mcp && uv publish dist/agentkit_mcp-*
```

- 워크스페이스 의존성(`workspace = true`)은 빌드 시 `pyproject.toml`의 `agentkit-core>=X.Y.Z` 요구사항 그대로 들어갑니다. 하한을 실제 배포된 core 버전에 맞추세요.
- PyPI 이름은 선착순입니다. `rename.py` 전에 원하는 이름이 비어 있는지 확인하세요.

## 템플릿을 내 프로젝트로 바꿀 때 체크리스트

- [ ] `uv run scripts/rename.py --name ...` 실행 후 `uv sync && uv run scripts/check.py`
- [ ] `schemas.py`, `operations.py`의 `echo` 예제를 실제 operation으로 교체
- [ ] `DEFAULT_BASE_URL`과 `AgentkitContext` 필드(api_key 외 필요한 설정) 조정
- [ ] CLI command, MCP tool 이름/설명 교체
- [ ] `skills/<name>/SKILL.md` description(트리거 문구)과 operation 표 재작성
- [ ] `assets/logo.svg`, README 상단 문구, LICENSE 저작권자 수정
- [ ] Remote MCP가 필요 없으면 `apps/remote-mcp` 삭제
