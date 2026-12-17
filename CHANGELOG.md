# 변경 내역

## 1.1.0 (2026-12-17)

### 올리기 전에 확인할 것

- 1.0.0에서 만든 승인 기록은 `validate --release`를 통과하지 못합니다. `sheets`를 실행해 시트를 확인한 뒤 `approve`를 다시 실행합니다.
- `compose --preset`은 3D 렌더가 없으면 실패합니다. 평면 기기를 쓰려면 `--flat-devices`를 붙입니다.
- `orchestrate --dry-run`의 상태는 `passed`가 아니라 `dry_run`입니다. `orchestrate --release`는 동작하지 않던 옵션이라 없앴습니다.
- `init`은 기존 설정을 덮어쓰지 않습니다. 덮어쓰려면 `--force`를 붙입니다.
- `watch_paths`에 파일이 없는 경로가 있으면 빌드 전에 실패합니다. 화면은 10개까지 지정할 수 있습니다.
- Xcode 계열 빌드는 `CODE_SIGNING_ALLOWED=NO` 대신 임시 서명을 씁니다. 다른 서명이 필요하면 `adapter.extra_xcodebuild_args`에 적습니다.

### 고친 문제

- `render-3d`의 결과가 `compose --preset`에 쓰이지 않아 항상 평면 기기가 나오던 문제
- 설정에 없는 배지 문구("LIVE GPS TRACK" 등)가 카드에 찍히던 문제
- 아랍어·히브리어·힌디어·태국어 카피가 빈 네모로 찍힌 채 검증을 통과하던 문제
- 없는 시트 경로로도 승인되던 문제
- 시트를 만든 뒤 추가한 화면이 어느 시트에도 없는데 함께 승인되던 문제
- 확인할 카드가 없는 검증 항목이 `passed`로 표시되던 문제
- 설정에 없는 언어나 기기 이름을 주면 0장을 검사하고 통과하던 문제
- `compose --design blender-3d`가 `render-3d` 결과를 읽지 못하던 문제
- 다른 앱 폴더에서 명령을 실행할 수 없던 문제
- 실행 파일 이름이 번들 이름과 다르면 바이너리 변경을 감지하지 못하던 문제
- App Group을 쓰는 앱을 캡처할 수 없던 문제
- 원본 캡처의 배터리가 충전 중으로, iPad 화면 모서리에 창 조절 손잡이가 찍히던 문제
- 3D 기기의 Dynamic Island가 회색으로 보이고 위치가 어긋나던 문제
- 심볼이 다른 `PosterBoard` 충돌까지 알려진 시스템 문제로 넘기던 문제

### 추가한 기능

- 설치 없이 실행하는 `kit.py`
- `orchestrate --preset`, `render-3d --preset`, 3D 렌더 단계
- 검증 항목별 `passed`, `failed`, `not_checked` 보고
- `simulator.fixture_dir`, `simulator.ready_timeout_seconds`, `simulator.ipad_full_screen` 설정
- `orchestrate --observe-known-system-crashes`
- 1206 x 2622 등 App Store Connect가 허용하는 크기 추가

## 1.0.0 (2026-12-16)

- 첫 공개
