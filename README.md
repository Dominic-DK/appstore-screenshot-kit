# appstore-screenshot-kit

> 어떤 iOS 앱이든 **일회용 격리 시뮬레이터 + Blender Cycles 3D 티타늄 목업 + 5가지 다이나믹 멀티카드 스프레드 프리셋 + 12단계 SHA-256 봉인 게이트**로 재현 가능한 앱스토어 스크린샷 팩을 생성하는 범용 결정론 하네스 키트입니다.

![5 Dynamic 3D Spread Presets](docs/examples/hero-5-concepts.png)

Xcode, XcodeGen, SwiftPM, Flutter, React Native, Prebuilt `.app` 번들을 단일 설정 파일(`fastlane/screenshot-copy.json`)로 지원합니다.
실제 출시 중인 iOS 앱 두 곳(`Askew`, `Readlate`)의 스크린샷 파이프라인을 `agent-doctor`로 진단해 비결정론 결함을 제거하고, Pinterest 및 Apple Design Award 수상작(`Structured`, `Flighty`, `Gentler Streak`, `Opal`) 레퍼런스 연구([docs/REFERENCES.md](docs/REFERENCES.md))를 바탕으로 2장 경계 횡단 3D 스프레드·상하 S커브·돌출 Bento 위젯 엔진까지 범용 패키지로 통합했습니다.

---

## 5가지 다이나믹 컨셉 예시 (실제 Blender 3D + 내장 `--preset`)

아래 예시는 가상 인앱 화면 20종을 합성한 뒤 `screenshot_kit/blender_rig.py`로 **실제 Blender Cycles 3D 티타늄 iPhone 하드웨어**를 렌더링하고 `python3 examples/generate_showcase.py`로 100% 결정론 코드 생성한 결과물입니다.

### 01. 3D Diptych Spread (`--preset 3d-diptych`)
2장씩 `2W x H` 마스터로 묶어 3D 실버 티타늄 기기와 확대 콜아웃이 카드 경계를 자연스럽게 넘나드는 2+2 에디토리얼 스프레드입니다.
![3D Diptych Showcase](docs/examples/concept-01-3d-diptych.png)

### 02. Kinetic S-Curve Panorama (`--preset kinetic-scurve`)
4장 전체를 가로지르는 스피드 트랙 위에 상단·하단 헤드라인과 3D 블랙 티타늄 기기가 S커브로 교차하며, 4번 카드는 상·하단 듀얼 분할 히어로로 마무리합니다.
![Kinetic S-Curve Showcase](docs/examples/concept-02-kinetic-scurve.png)

### 03. Cinema Flight-Deck (`--preset cinema-flightdeck`)
시안 림라이트 3D 블랙 티타늄 기기가 1-2번 경계를 가로지르고, 3번 돌출 Bento 스택과 4번 상·하단 듀얼 하드웨어 분할(Live Activity)로 이어지는 다크 스튜디오 구성입니다.
![Cinema Flight-Deck Showcase](docs/examples/concept-03-cinema-flightdeck.png)

### 04. Bento Pop-Out & Stickers (`--preset bento-popout`)
고채도 컬러 블록 2+2 페어, 기울어진 스티커 배지, 베젤 밖으로 튀어나와 카드 경계를 잇는 플로팅 Bento 위젯 구성입니다.
![Bento Pop-Out Showcase](docs/examples/concept-04-bento-popout.png)

### 05. Fintech Dual-Phone Duet (`--preset fintech-duet`)
1-2번 카드 경계에 두 대의 3D 기기가 앞뒤로 겹치는 듀엣 구도와 상단·하단 대각선 카피 밸런스, 떠 있는 메탈 카드 콜아웃 구성입니다.
![Fintech Duet Showcase](docs/examples/concept-05-fintech-duet.png)

```bash
# 1) 헤드리스 Blender Cycles로 내 앱 실제 스크린샷을 3D 티타늄 기기에 자동 렌더
appstore-screenshot-kit render-3d --config fastlane/screenshot-copy.json --locale ko --finish silver-titanium

# 2) 다이나믹 멀티카드 스프레드 프리셋 적용 (3d-diptych | kinetic-scurve | cinema-flightdeck | bento-popout | fintech-duet)
appstore-screenshot-kit compose --config fastlane/screenshot-copy.json --device-family iphone --preset 3d-diptych

# 3) 위 5가지 쇼케이스 예시 이미지 직접 재생성
python3 examples/generate_showcase.py
```

---

## 왜 만들었는가 (비결정론 스크린샷 파이프라인의 4가지 함정)

1. **오래된 시뮬레이터와 하드코딩된 런타임**: 기존 부팅 시뮬레이터를 재사용하면 해상도·언어·캐시가 섞이고, `iOS-27-0`처럼 런타임을 코드에 고정하면 구버전 런타임 삭제 직후 캡처가 중단됩니다.
2. **미구현 화면의 조용한 통과**: 앱에 특정 라우트가 빠져 있어도 홈 화면이 여러 번 중복 캡처된 채 단순 해상도 검사만 통과하는 사고가 발생합니다.
3. **에이전트와 스킬 문서의 지시 충돌**: 한쪽은 가로 배경 생성, 다른 쪽은 세로 배경 생성을 지시하거나, 로케일·페이지 수가 문서마다 달라지는 드리프트가 쌓입니다.
4. **재합성 뒤 옛 승인 재사용**: 카피나 레이아웃을 바꾼 뒤에도 이전 시각 검수 통과 상태가 그대로 남아 결함 있는 이미지가 업로드 폴더로 넘어갑니다.

---

## 핵심 아키텍처

```text
fastlane/screenshot-copy.json (단일 정본: 로케일 · 페이지 · 카피 · 어댑터 · 규격)
   │
   ├─ 1단계 preflight   : 스키마 검사 · 디스크 여유 공간(15GB) · 최신 iOS SimRuntime 동적 탐색
   ├─ 2단계 capture     : fcntl 호스트 잠금 → 일회용 시뮬레이터 생성 → 원본 PNG + SHA-256 영수증 → 자동 삭제
   ├─ 3단계 backgrounds : 세로 2:3 AI 배경 커버 크롭 · 상단 텍스트 영역 밝기 보정(188 이상) · 그라데이션 폴백
   ├─ 4단계 compose     : Classic 프레임 / Editorial 타이포그래피 / Blender 3D P2 스프레드 (앱 UI 무손실)
   ├─ 5단계 sheets      : 업로드 폴더 바깥에 로케일별 컨택트 시트 + 오프라인 HTML 갤러리 생성
   └─ 6단계 validate    : 12단계 Fail-Closed 검증 + SHA-256 시각 승인 봉인(--release)
```

---

## 지원 빌드 어댑터 (6종)

| `adapter.kind` | 대상 프로젝트 | 동작 방식 |
| --- | --- | --- |
| `xcode` | `.xcodeproj` / `.xcworkspace` | `xcodebuild build -destination 'generic/platform=iOS Simulator'` |
| `xcodegen` | `project.yml` | `xcodegen generate` 실행 후 `xcodebuild` |
| `swiftpm` | `Package.swift` iOS 스킴 | SwiftPM 스킴 시뮬레이터 빌드 |
| `flutter` | Flutter iOS 앱 | `flutter build ios --simulator --debug --no-codesign` |
| `react-native` | React Native iOS 워크스페이스 | `xcodebuild` + `FORCE_BUNDLING=1` |
| `prebuilt` | Tuist · Bazel · Expo · CI 산출물 | 기존 `.app` 번들 바이너리·소스 해시 검증 후 바로 캡처 |

---

## 빠른 시작

Python 3.10 이상과 `Pillow`만 있으면 동작합니다(3D 스프레드 모드에서만 선택적으로 Blender 사용).

```bash
git clone https://github.com/Dominic-DK/appstore-screenshot-kit.git
cd appstore-screenshot-kit
pip install -e .

# 1단계: 새 앱용 설정 파일 생성
appstore-screenshot-kit init --app-name "MyApp" --bundle-id "com.example.myapp" --adapter xcode

# 2단계: 스키마 · 디스크 여유 · 설치된 iOS 시뮬레이터 런타임 점검
appstore-screenshot-kit preflight --config fastlane/screenshot-copy.json

# 3단계: iPhone → iPad 순차 원본 캡처 (자동 시뮬레이터 생성·삭제)
appstore-screenshot-kit capture --config fastlane/screenshot-copy.json --device-family iphone
appstore-screenshot-kit capture --config fastlane/screenshot-copy.json --device-family ipad --skip-build

# 4단계: 배경 후처리 및 카드 합성 (classic | editorial | blender-3d)
appstore-screenshot-kit backgrounds --config fastlane/screenshot-copy.json
appstore-screenshot-kit compose --config fastlane/screenshot-copy.json --device-family iphone --design classic
appstore-screenshot-kit compose --config fastlane/screenshot-copy.json --device-family ipad --design classic

# 5단계: 컨택트 시트 생성 및 12단계 검증
appstore-screenshot-kit sheets --config fastlane/screenshot-copy.json
appstore-screenshot-kit validate --config fastlane/screenshot-copy.json

# 6단계: 컨택트 시트를 육안으로 확인한 뒤 SHA-256 시각 승인 봉인
appstore-screenshot-kit approve --config fastlane/screenshot-copy.json \
  --reviewer "owner" \
  --sheets "docs/harness/appstore-screenshots/contact-sheets/ko-iphone.jpg"
appstore-screenshot-kit validate --config fastlane/screenshot-copy.json --release
```

전체 단계를 경계 상한과 JSONL 실행 원장으로 한 번에 점검하려면 통합 오케스트레이터를 실행합니다.

```bash
appstore-screenshot-kit orchestrate --config fastlane/screenshot-copy.json --design classic --dry-run
```

---

## 12단계 결정론 검증 게이트 (`validate` / `validate --release`)

1. 로케일·기기 패밀리·페이지 커버리지 정확 일치 및 업로드 폴더 잉여 PNG 차단
2. Apple App Store Connect 공식 규격 픽셀 크기 및 엄격 `RGB` 모드(알파 채널 금지) 확인
3. 단색·빈 화면 엔트로피 차단
4. 동일 로케일 내 페이지별 원본 PNG SHA-256 중복 차단(미구현 라우트 홈 화면 반복 캡처 방지)
5. `screenshot-copy.json` SHA-256 및 카드별 `[headline, subline]` 일치 확인
6. 원시 캡처 매니페스트 → 원본 PNG → 합성 매니페스트 → 최종 카드 SHA-256 출처 체인 검증
7. 캡처 이후 앱 소스·바이너리 SHA-256 변경(드리프트) 차단
8. 앱 영수증(`screenshot-receipt.json`) 활성화 시 번들 언어, 라우트, 오프라인 픽스처 요청 검증
9. 일회용 시뮬레이터 삭제 완료 증명(`cleanup.deleted_owned_device`) 확인
10. 카피와 디바이스 프레임 겹침(최소 여백 24px), 캔버스 잘림, 앱 UI 픽셀 무손실(`ui_pixels_repainted: false`) 확인
11. `blender-3d` 모드일 때 `2W x H` 마스터 슬라이스 픽셀 동일성 및 UV 쿼드 수학적 정합성 검증
12. `--release` 모드에서 `_visual-qa.json`의 `release_ready` 상태, 런타임 크래시 무결성, 모든 매니페스트·최종 PNG SHA-256 봉인 일치 검증

---

## 에이전트 하네스 및 AI 도구 연동

- `SKILL.md`: Claude Code, Antigravity(Gemini), Codex에 스킬로 바로 연결해 사용할 수 있습니다.
- `.claude/agents/`: 역할과 입출력 JSON 계약, 검증 명령이 분리된 4개 선언형 에이전트(`screenshot-director`, `screenshot-engineer`, `screenshot-compositor`, `screenshot-qa`)를 포함합니다.
- `templates/swift/ScreenshotFixtureTemplate.swift`: SwiftUI/UIKit 앱에 바로 복사해 쓰는 `#if DEBUG && targetEnvironment(simulator)` 오프라인 `URLProtocol` 차단 및 영수증 기록 템플릿을 제공합니다.

---

## 테스트

시뮬레이터가 없는 CI 환경에서도 전체 단위 테스트가 동작합니다.

```bash
python3 -m unittest discover -s tests -v
```
