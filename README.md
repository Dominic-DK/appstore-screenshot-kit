# appstore-screenshot-kit

iOS 앱을 시뮬레이터에서 직접 실행해 캡처하고, 카피와 3D 기기 목업을 얹어 App Store Connect 규격의 스크린샷을 만드는 명령줄 도구입니다. 모든 이미지가 어느 빌드의 어느 화면에서 나왔는지 SHA-256으로 기록하며, 사람이 확인한 뒤 파일이 바뀌면 출시 검증을 통과하지 못합니다.

*Captures your iOS app in a throwaway simulator, composes localized App Store screenshots with Blender-rendered iPhones, and blocks release when any pixel changes after review. Docs are in Korean; commands and config keys are in English.*

![내장 프리셋 5종](docs/examples/hero-5-concepts.png)

## 이런 문제를 막습니다

- **화면이 빠졌는데 통과하는 일**: 앱에 없는 화면을 요청하면 홈 화면이 여러 번 찍히기 쉽습니다. 같은 언어 안에서 원본이 겹치면 실패합니다.
- **오래된 빌드로 만든 이미지**: 캡처 뒤 소스가 바뀌거나 캡처 뒤 3D 렌더를 다시 하지 않으면 합성 또는 검증에서 멈춥니다.
- **읽을 수 없는 글자**: 아랍어·히브리어·힌디어·태국어를 포함해 카피의 모든 글자를 그릴 수 있는 글꼴만 씁니다. 그런 글꼴이 없으면 빈 네모를 찍지 않고 중단합니다.
- **보지 않고 한 승인**: 언어와 기기별 검토 시트를 모두 지정해야 승인할 수 있습니다. 시트를 만든 뒤 카드가 바뀌었으면 거부합니다.

## 빠른 시작

macOS, Xcode, Python 3.10 이상, Pillow가 필요합니다. 3D 기기를 쓰려면 Blender도 설치합니다. 키트 자체는 설치하지 않아도 되며, 내 앱 폴더에서 `kit.py`를 실행합니다.

```bash
git clone https://github.com/Dominic-DK/appstore-screenshot-kit.git $HOME/appstore-screenshot-kit
python3 -m pip install Pillow   # Homebrew Python이면 brew install pillow
KIT=$HOME/appstore-screenshot-kit/kit.py

cd $HOME/MyApp
python3 $KIT init --app-name "MyApp" --bundle-id "com.example.myapp" --adapter xcode
```

`fastlane/screenshot-copy.json`이 생깁니다. 언어, 화면, 카피, 빌드 정보를 이 파일 하나에 적습니다. 이어서 [앱 쪽 준비](#앱-쪽-준비)를 마치고 실행합니다.

```bash
# 설정, 디스크 여유, 빌드 파일, 시뮬레이터를 점검합니다
python3 $KIT preflight

# 빌드, iPhone·iPad 캡처, 3D 렌더, 합성, 검토 시트, 검증을 차례로 실행합니다
python3 $KIT orchestrate --preset 3d-diptych
```

결과를 눈으로 확인한 다음 승인합니다.

```bash
open docs/harness/appstore-screenshots/contact-sheets/index.html
python3 $KIT approve --reviewer "이름" --sheets docs/harness/appstore-screenshots/contact-sheets/*.jpg
python3 $KIT validate --release
```

| 결과물 | 위치 |
| --- | --- |
| 업로드할 카드 | `fastlane/screenshots-combined/<언어>/<기기>-<화면>.png` |
| 손대지 않은 원본 캡처 | `fastlane/screenshots/<언어>/raw/<기기>/` |
| 검토 시트와 HTML 갤러리 | `docs/harness/appstore-screenshots/contact-sheets/` |
| 검증 결과와 승인 기록 | `fastlane/screenshots-combined/_validation.json`, `_visual-qa.json` |

`.derivedData/`, `_workspace/`, `review/`는 중간 산출물이므로 앱 레포의 `.gitignore`에 넣습니다.

App Store Connect 업로드는 하지 않습니다. 승인한 폴더를 Fastlane이나 웹에서 직접 올립니다.

## 앱 쪽 준비

키트는 앱을 실행할 때 `-screenshotMode -screenshotRoute <route> -screenshotLocale <언어>`를 넘깁니다. 앱은 이 값을 읽어 해당 화면을 바로 열어야 합니다.

SwiftUI와 UIKit 앱은 [ScreenshotFixtureTemplate.swift](templates/swift/ScreenshotFixtureTemplate.swift)를 복사해 시작할 수 있습니다. 시뮬레이터의 Debug 빌드에서만 컴파일되며 다음 세 가지를 맡습니다.

1. 실행 인자에서 화면과 언어를 읽습니다.
2. `URLSession.shared` 요청을 가로채 준비한 JSON으로 응답하고, 나머지 요청은 막습니다. 별도 `URLSessionConfiguration`을 쓰는 앱은 `protocolClasses`에 `ScreenshotKitOfflineProtocol`을 추가합니다.
3. 화면이 준비되면 영수증을 남깁니다. 키트는 영수증을 확인한 뒤 촬영합니다.

```swift
@main struct MyApp: App {
    init() {
        #if DEBUG && targetEnvironment(simulator)
        ScreenshotKitFixture.bootstrap()
        #endif
    }
}
// 데이터를 불러온 화면에서: ScreenshotKitFixture.markReady()
```

2번과 3번을 쓰려면 설정의 `simulator`에 두 값을 추가합니다.

```json
"simulator": {
  "fixture_dir": "fastlane/screenshot-fixtures",
  "receipt_filename": "screenshot-receipt.json"
}
```

응답 파일은 `<fixture_dir>/<언어>/<화면>.json`에서 먼저 찾고, 없으면 `<fixture_dir>/<화면>.json`을 씁니다. 형식은 `{"responses": {"/v1/items": {...}}}`입니다. 앱 그룹 컨테이너를 쓰는 앱은 `simulator.app_group`과 `bootstrap(appGroupIdentifier:)`에 같은 값을 적습니다. 앱 그룹은 Xcode로 빌드하는 방식에서만 확인했습니다.

## 디자인 고르기

### 여러 장이 이어지는 프리셋 (`--preset`, iPhone 전용)

2장에서 10장까지 쓸 수 있습니다. 예시에 나온 앱 화면은 [generate_showcase.py](examples/generate_showcase.py)가 만든 가상 화면이며, 기기는 Blender Cycles로 렌더한 것입니다.

| 프리셋 | 구성 |
| --- | --- |
| `3d-diptych` | 밝은 2장과 어두운 2장. 은색 티타늄 기기가 카드 경계에 걸칩니다 |
| `kinetic-scurve` | 제목과 검은색 티타늄 기기가 위아래로 번갈아 놓입니다 |
| `cinema-flightdeck` | 어두운 배경에 청록색 조명. 첫 장은 기기 없이 앱 화면만 크게 보여 줍니다 |
| `bento-popout` | 선명한 색 블록과 확대한 앱 화면 조각 |
| `fintech-duet` | 대각선으로 나눈 배경에 기기 두 대가 나란히 놓입니다 |

<details>
<summary>프리셋별 예시 이미지</summary>

![3d-diptych](docs/examples/concept-01-3d-diptych.png)
![kinetic-scurve](docs/examples/concept-02-kinetic-scurve.png)
![cinema-flightdeck](docs/examples/concept-03-cinema-flightdeck.png)
![bento-popout](docs/examples/concept-04-bento-popout.png)
![fintech-duet](docs/examples/concept-05-fintech-duet.png)

</details>

프리셋에는 두 가지를 더할 수 있습니다. 설정 파일의 최상위에 적습니다.

```json
"preset_badges": {"ko": {"01-home": "새 위젯 3종"}},
"preset_callouts": {"01-home": [76, 448, 1244, 860]}
```

- `preset_badges`: 기울어진 배지에 넣을 문구입니다. `kinetic-scurve`, `bento-popout`, `cinema-flightdeck` 첫 장에서 씁니다. 적지 않으면 배지를 그리지 않으며, `bento-popout`만 `theme.brand_label`을 대신 넣습니다.
- `preset_callouts`: 원본 캡처에서 확대할 영역입니다. 왼쪽, 위, 오른쪽, 아래 픽셀 순서로 적습니다. `3d-diptych`, `bento-popout`, `fintech-duet`에서 씁니다.

두 값 모두 언어별로 나눠 적거나 모든 언어에 공통으로 적을 수 있습니다.

### 한 장씩 완결되는 디자인 (`--design`)

| 디자인 | 구성 | 기기 |
| --- | --- | --- |
| `classic` | 카피 아래에 기기 프레임. 배경 이미지를 넣을 수 있습니다 | iPhone, iPad |
| `editorial` | 큰 글자 중심의 여백이 많은 구성 | iPhone, iPad |
| `blender-3d` | 2장씩 이어지는 3D 구성. 화면 수가 짝수여야 합니다 | iPhone |

`orchestrate --preset`을 쓰면 iPad 카드는 `--design`에 지정한 디자인으로 만듭니다(기본값 `classic`). Blender가 없으면 `--flat-devices`로 평면 기기를 쓸 수 있으며, 이 사실은 검증 결과에 경고로 남습니다.

## 단계별로 실행하기

카피만 고쳤을 때처럼 일부만 다시 만들 때 씁니다.

```bash
python3 $KIT capture --device-family iphone
python3 $KIT capture --device-family ipad --skip-build
python3 $KIT backgrounds                       # classic에서 배경 이미지를 쓸 때만
python3 $KIT render-3d --preset 3d-diptych     # 캡처가 바뀌었을 때만
python3 $KIT compose --device-family iphone --preset 3d-diptych
python3 $KIT compose --device-family ipad --design classic
python3 $KIT sheets
python3 $KIT validate
```

`orchestrate --skip-capture --preset 3d-diptych`도 같은 일을 하며, 이미 맞는 3D 렌더는 다시 만들지 않습니다. 디자인은 저장되지 않으므로 실행할 때마다 적습니다. `--dry-run`은 설정과 빌드 준비만 점검하고 나머지 단계를 `skipped`로 기록합니다.

## 지원하는 프로젝트

| `adapter.kind` | 대상 | 방식 |
| --- | --- | --- |
| `xcode` | `.xcodeproj`, `.xcworkspace` | `xcodebuild` |
| `xcodegen` | `project.yml` | `xcodegen generate` 후 `xcodebuild` |
| `swiftpm` | `Package.swift`의 iOS 스킴 | `xcodebuild` |
| `flutter` | Flutter 앱 | `flutter build ios --simulator` |
| `react-native` | React Native 워크스페이스 | `xcodebuild`와 `FORCE_BUNDLING=1` |
| `prebuilt` | Tuist, Bazel, Expo, CI에서 만든 `.app` | 빌드 없이 바로 캡처 |

`xcodegen`은 저장소 밖의 시험 앱으로 빌드부터 출시 검증까지 확인했습니다. 시험 앱은 저장소에 들어 있지 않습니다. 나머지는 빌드 명령 구성만 단위 테스트로 확인합니다. Xcode로 빌드하는 네 가지 방식은 개발자 계정이 필요 없는 임시 서명을 씁니다.

`watch_paths`에 소스 폴더를 적으면 캡처 뒤 소스가 바뀌었는지 검사합니다. 파일이 없는 경로를 적으면 `preflight`가 실패합니다.

## 검증 항목

`validate`는 항목마다 `passed`, `failed`, `not_checked`와 이유를 알려 줍니다. 확인할 자료가 없던 항목은 통과로 표시하지 않습니다.

| | 항목 | 확인하는 내용 |
| --- | --- | --- |
| 1 | `coverage` | 모든 언어·기기·화면이 있고, 업로드 폴더에 다른 이미지가 없는지 |
| 2 | `apple_spec` | App Store Connect 허용 크기와 알파 채널 없는 RGB인지 |
| 3 | `blank_card` | 단색 이미지가 아닌지 |
| 4 | `duplicate_screen` | 같은 언어에서 서로 다른 화면이 찍혔는지 |
| 5 | `copy_match` | 카드의 카피가 설정 파일과 같은지 |
| 6 | `provenance` | 캡처, 원본, 합성, 최종 카드의 해시가 이어지는지 |
| 7 | `source_drift` | 캡처 뒤 앱 소스가 바뀌지 않았는지 |
| 8 | `app_receipt` | 앱이 알린 언어·화면이 맞고 외부 요청이 없었는지 |
| 9 | `simulator_cleanup` | 만든 시뮬레이터를 지웠는지 |
| 10 | `layout` | 카피와 기기가 겹치거나 잘리지 않았는지, 앱 화면을 덧칠하지 않았는지 |
| 11 | `spread_slice` | `blender-3d` 카드가 이어 만든 원본을 그대로 자른 것인지 |
| 12 | `release_seal` | 승인한 뒤 바뀐 파일이 없고, 캡처 중 앱이 충돌하지 않았는지 |

9번과 12번은 `--release`에서 확인합니다.

## 시뮬레이터와 충돌 기록

캡처할 때마다 시뮬레이터를 새로 만들고 끝나면 그 시뮬레이터만 지웁니다. 원래 있던 시뮬레이터는 사용하지 않습니다.

캡처 중 충돌 기록이 생기면 바로 멈추고 다시 시도하지 않습니다. iOS 27 시뮬레이터에서는 앱과 관계없이 `AppIntentsLiveEntityService` 같은 시스템 서비스가 충돌하는 일이 있습니다. 오류 메시지가 알려진 시스템 문제라고 안내하면 다음 옵션으로 계속할 수 있습니다.

```bash
python3 $KIT orchestrate --preset 3d-diptych --observe-known-system-crashes
```

프로세스와 충돌 위치가 알려진 기록과 정확히 같을 때만 넘어가고, 해당 사실을 검증 결과에 경고로 남깁니다. 앱이 충돌하면 이 옵션을 써도 멈춥니다.

## AI 코딩 도구에서 쓰기

[SKILL.md](SKILL.md)가 있는 폴더를 도구의 스킬 폴더에 연결합니다. 스킬과 에이전트 문서의 명령은 첫 번째 경로를 사용하므로, 어떤 도구를 쓰든 이 링크는 만들어야 합니다.

```bash
mkdir -p $HOME/.agents/skills $HOME/.claude/skills
ln -s $HOME/appstore-screenshot-kit $HOME/.agents/skills/appstore-screenshot-kit
ln -s $HOME/appstore-screenshot-kit $HOME/.claude/skills/appstore-screenshot-kit   # Claude Code를 쓸 때
```

`.claude/agents/`에는 카피, 캡처, 합성, 검수를 나눠 맡는 에이전트 4개가 있습니다. 검수 에이전트에는 파일 편집 도구를 주지 않았습니다.

## 알아 둘 점

- 글꼴은 macOS 시스템 글꼴을 사용합니다. macOS 버전이 다르면 줄바꿈과 픽셀이 달라질 수 있습니다.
- 카피에 이모지는 쓸 수 없습니다.
- 내장 3D 기기는 iPhone 한 종류입니다. iPad 3D는 직접 만든 `.blend` 파일과 [pose_bank_runner.py](templates/blender/pose_bank_runner.py)가 필요합니다.
- iPhone Duo 크기는 아직 지원하지 않습니다.
- 자동 검증은 카피의 자연스러움이나 화면의 매력을 판단하지 않습니다. 검토 시트를 직접 보는 단계가 필요한 이유입니다.

## 개발

시뮬레이터와 Blender 없이 macOS에서 실행됩니다. 이 README와 스킬 문서에 적힌 명령이 실제 옵션과 맞는지도 테스트합니다.

```bash
python3 -m unittest discover -s tests
python3 examples/generate_showcase.py   # 예시 이미지 다시 만들기, Blender 필요
```

구조는 [DESIGN.md](DESIGN.md), 프리셋의 바탕이 된 레이아웃 조사는 [docs/REFERENCES.md](docs/REFERENCES.md), 변경 내역은 [CHANGELOG.md](CHANGELOG.md)에 있습니다. MIT 라이선스입니다.
