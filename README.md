# AI Symbol Patch

프로젝트 안에서 AI가 클래스·메서드·함수를 ID로 탐색하고 지정한 코드만 수정하도록 돕는 Python CLI 도구입니다.

## 구성

- `src/aisympatch_python.py`: Python 심볼 탐색·수정과 클래스 생성·삭제
- `src/aisympatch_web.py`: JavaScript·TypeScript 심볼 탐색·수정, HTML·CSS 구간 수정
- `human/`: 심볼 ID와 소스 경로를 연결하는 사람이 관리하는 Markdown 문서
- `ai/deps.json`: 기록된 심볼 의존성

## 시작

Python 3이 필요합니다. 도구는 프로젝트 루트의 `src/`, `human/`, `ai/` 구조를 사용합니다. 대상 소스를 `src/` 아래에 두고 심볼 문서를 `human/classes/` 또는 `human/modules/`에 등록합니다. 문서 형식은 `human/templates/`를 참고하세요.

등록된 Python 심볼을 확인합니다.

```sh
python3 src/aisympatch_python.py list
```

웹 심볼을 확인합니다.

```sh
python3 src/aisympatch_web.py list
```

이 저장소에는 대상 애플리케이션이 포함되지 않습니다. 기존 프로젝트에 두 도구 파일과 `ai/deps.json`, `human/` 구조를 복사해 사용하거나 이 구조에 프로젝트 코드를 추가하면 됩니다.

## 탐색 명령

두 도구는 `list`, `doc`, `deps`, `get`, `sig`, `find`, `peek`, `outline`, `patch`, `edit`, `refs`를 지원합니다. Python 도구는 `test`, `create-class`, `delete-class`도 지원합니다.

```sh
python3 src/aisympatch_python.py doc C001-M001
python3 src/aisympatch_python.py sig C001-M001
python3 src/aisympatch_python.py peek C001-M001 1 12
python3 src/aisympatch_python.py deps C001-M001
```

`sig`, `find`, `peek`, `outline`, `get`은 소스 리비전을 stderr로 출력합니다. `patch`와 `edit`에 같은 리비전을 `--rev`로 전달해야 하며, 소스가 바뀌었으면 수정이 거부됩니다. `patch`는 대상 코드 안에서 한 번만 일치하는 문자열을 요구합니다. 대체 내용은 stdin JSON 쌍으로 전달합니다.

```sh
printf '["old text","new text"]' | python3 src/aisympatch_python.py patch C001-M001 --rev REV
```

웹 도구에는 `peek-file`, `find-file`, `patch-file` 명령이 있습니다. `patch-file`도 리비전과 JSON 쌍을 요구합니다.

```sh
python3 src/aisympatch_web.py peek-file src/app.html 1 30
printf '["old text","new text"]' | python3 src/aisympatch_web.py patch-file src/app.html --rev REV
```

## 제한

웹 도구는 일반적인 JavaScript·TypeScript 선언을 찾는 가벼운 스캐너를 사용하며 완전한 언어 파서는 아닙니다. 의존성 결과는 `ai/deps.json`에 기록된 내용입니다. 웹 코드 편집 후 문법 검증은 자동으로 실행하지 않습니다.
