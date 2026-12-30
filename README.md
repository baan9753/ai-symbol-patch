# AI Symbol Patch

AI Symbol Patch는 AI가 함수 하나를 고치려고 프로젝트 파일을 통째로 읽는 일을 줄이기 위해 만든 코드 탐색·수정 CLI입니다. 사람이 관리하는 ID 문서가 심볼을 소스 위치에 연결하고, 도구는 해당 심볼과 필요한 의존성만 보여줍니다. 수정할 때는 읽은 소스 리비전과 정확히 한 번 일치하는 패치를 요구해 엉뚱한 코드 변경도 막습니다.

## 실제 토큰 비교

이전 무기 강화 게임 프로젝트에서 `C005-M013` 기본 검 구매 메서드를 수정하는 경우를 측정했습니다. 비교 기준은 전체 Python 소스 파일을 읽는 방식과 도구로 문서·대상 메서드·의존성만 읽는 방식입니다.

| 읽기 방식 | 입력 컨텍스트 | 토큰 |
| --- | --- | ---: |
| 전체 파일 | `src/game.py` 6,834바이트 | 1,560 |
| ID 문서 | `doc C005-M013` | 36 |
| 대상 메서드 | `get C005-M013` | 40 |
| 기록된 의존성 | `deps C005-M013` | 27 |
| 도구 방식 합계 | 문서 + 메서드 + 의존성 | 103 |

이 사례의 읽기 컨텍스트는 **1,560개에서 103개로 1,457개 감소(93.4%)**했습니다. `o200k_base` 토크나이저로 측정했습니다. CLI 명령과 도구 스키마, 요청문, 답변과 수정 결과에 드는 토큰은 포함하지 않았고, 작업에 따라 실제 절감률은 달라집니다. 이 수치는 한 프로젝트의 한 수정 사례이며 모든 작업에 같은 비율을 보장하지 않습니다.

## 구성

- `src/aisympatch_python.py`: Python 심볼 탐색·수정과 클래스 생성·삭제
- `src/aisympatch_web.py`: JavaScript·TypeScript 심볼 탐색·수정, HTML·CSS 구간 수정
- `human/`: 심볼 ID와 소스 경로를 연결하는 사람이 관리하는 Markdown 문서
- `ai/deps.json`: 기록된 심볼 의존성

## 시작

Python 3이 필요합니다. 도구는 프로젝트 루트의 `src/`, `human/`, `ai/` 구조를 사용합니다. 대상 소스를 `src/` 아래에 두고 심볼 문서를 `human/classes/` 또는 `human/modules/`에 등록합니다. 문서 형식은 `human/templates/`를 참고하세요.

```sh
python3 src/aisympatch_python.py list
python3 src/aisympatch_web.py list
```

이 저장소에는 대상 애플리케이션이 포함되지 않습니다. 기존 프로젝트에 두 도구 파일과 `ai/deps.json`, `human/` 구조를 복사해 사용하거나 이 구조에 프로젝트 코드를 추가하면 됩니다.

## 탐색과 수정

두 도구는 `list`, `doc`, `deps`, `get`, `sig`, `find`, `peek`, `outline`, `patch`, `edit`, `refs`를 지원합니다. Python 도구는 `test`, `create-class`, `delete-class`도 지원합니다.

```sh
python3 src/aisympatch_python.py doc C001-M001
python3 src/aisympatch_python.py sig C001-M001
python3 src/aisympatch_python.py peek C001-M001 1 12
python3 src/aisympatch_python.py deps C001-M001
```

`sig`, `find`, `peek`, `outline`, `get`은 소스 리비전을 stderr로 출력합니다. `patch`와 `edit`에 같은 리비전을 `--rev`로 전달해야 하며, 소스가 바뀌었으면 수정이 거부됩니다. `patch`는 대상 코드 안에서 한 번만 일치하는 문자열을 요구합니다.

```sh
printf '["old text","new text"]' | python3 src/aisympatch_python.py patch C001-M001 --rev REV
```

웹 도구에는 `peek-file`, `find-file`, `patch-file` 명령이 있습니다. `patch-file`도 리비전과 JSON 쌍을 요구합니다.

```sh
python3 src/aisympatch_web.py peek-file src/app.html 1 30
printf '["old text","new text"]' | python3 src/aisympatch_web.py patch-file src/app.html --rev REV
```

## 제한

웹 도구는 일반적인 JavaScript·TypeScript 선언을 찾는 가벼운 스캐너를 사용하며 완전한 언어 파서는 아닙니다. 의존성 결과는 `ai/deps.json`에 기록된 내용입니다. 웹 코드 편집 후 문법 검증은 자동 실행하지 않습니다.
