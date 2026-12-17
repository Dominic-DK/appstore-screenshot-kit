---
name: appstore-screenshot-kit
description: iOS 앱을 일회용 시뮬레이터에서 실제로 캡처하고 다국어 카피와 Blender 3D 기기를 합성해 App Store Connect 규격 스크린샷을 만들고 검증·승인까지 처리한다. "앱스토어 스크린샷 만들어줘", "스토어 이미지 다시 뽑아줘", "스크린샷 카피 바꿔줘", "스크린샷 언어 추가", "스크린샷 검증해줘", "App Store screenshots", "3D device mockup" 요청에 사용한다. 이미 있는 이미지 한 장의 목업 합성이나 Android 스토어 이미지에는 쓰지 않는다.
---

# appstore-screenshot-kit

스크린샷을 만들 **앱 레포의 루트**에서 실행한다. 키트를 설치할 필요는 없다.

```bash
KIT=$HOME/.agents/skills/appstore-screenshot-kit/kit.py   # 이 SKILL.md와 같은 폴더
```

셸 상태가 이어지지 않는 도구에서는 명령마다 `KIT=...`을 함께 적는다.

## 먼저 상황을 고른다

| 상황 | 할 일 |
| --- | --- |
| `fastlane/screenshot-copy.json`이 없다 | 아래 1번부터 |
| 앱 화면이나 코드가 바뀌었다 | `orchestrate` |
| 카피, 색, 디자인만 바꾼다 | `orchestrate --skip-capture`에 쓰던 `--preset`이나 `--design`을 함께 적는다. 빼면 `classic`으로 바뀐다 |
| 언어나 화면을 추가한다 | 설정을 고친 뒤 `orchestrate` |
| 결과만 점검한다 | `validate` |

앱 레포에 자체 스크린샷 스크립트나 문서가 있으면 그쪽 규칙이 우선한다.

## 1. 설정과 앱 준비

```bash
python3 $KIT init --app-name "MyApp" --bundle-id "com.example.myapp" --adapter xcode
python3 $KIT preflight
```

- `init`은 기존 설정을 덮어쓰지 않는다. `--force`는 사용자가 새로 시작하겠다고 할 때만 쓴다.
- `adapter.watch_paths`에 앱 소스 폴더를 적는다. 비워 두면 캡처 뒤 소스 변경을 검사하지 못한다.
- 앱이 `-screenshotRoute <route>`를 읽어 해당 화면을 열어야 한다. 처리하는 코드가 없으면 `templates/swift/ScreenshotFixtureTemplate.swift`를 앱에 추가한다.
- 카피는 앱에 실제로 있는 기능만 쓴다. 숫자, 수상, 순위, 사용자 수는 사용자가 근거를 준 것만 쓴다.

## 2. 만들기

```bash
python3 $KIT orchestrate --preset 3d-diptych
```

- 프리셋: `3d-diptych`, `kinetic-scurve`, `cinema-flightdeck`, `bento-popout`, `fintech-duet`. iPhone에만 적용되고 iPad는 `--design classic` 또는 `--design editorial`로 만든다.
- 한 장씩 완결되는 구성을 원하면 `--preset` 없이 `--design`만 쓴다.
- Blender가 없으면 사용자에게 알리고, 동의하면 `--flat-devices`를 붙인다.
- `known iOS simulator fault`라는 오류가 나면 충돌한 프로세스 이름을 사용자에게 알린 뒤 `--observe-known-system-crashes`로 다시 실행한다. 앱이 충돌했다면 이 옵션을 쓰지 말고 원인을 찾는다.

## 3. 눈으로 확인하고 승인

`docs/harness/appstore-screenshots/contact-sheets/`의 **모든 JPG를 이미지로 연다.** 시트마다 다음을 확인한다.

- 카피와 앱 화면의 언어가 파일 이름의 언어와 같은가
- 글자가 잘리거나 네모로 나오지 않았는가, 기기가 제목을 가리지 않는가
- 로딩 화면, 빈 목록, 오류 문구, 테스트 데이터가 찍히지 않았는가
- 카피가 말하는 기능이 그 화면에 보이는가

문제가 있으면 설정이나 앱을 고쳐 다시 만든다. 이미지를 직접 수정하지 않는다. 모두 괜찮을 때만 승인한다.

```bash
python3 $KIT approve --reviewer "이름" --sheets docs/harness/appstore-screenshots/contact-sheets/*.jpg
python3 $KIT validate --release
```

`_visual-qa.json`이나 매니페스트의 해시를 손으로 고쳐 통과시키지 않는다.

## 보고할 내용

- 만든 장수와 언어, `validate`의 `passed`, `warnings`, `not_checked` 항목
- 업로드는 하지 않았다는 사실. App Store Connect 업로드는 사용자 승인을 따로 받는다

단계별 명령과 설정 설명은 README.md, 내부 구조는 DESIGN.md에 있다. 역할을 나눠 맡길 때는 `.claude/agents/`의 `screenshot-director`, `screenshot-engineer`, `screenshot-compositor`, `screenshot-qa`를 쓴다.
