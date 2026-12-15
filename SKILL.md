---
name: appstore-screenshot-kit
description: Universal deterministic App Store screenshot harness & multi-engine compositor for iOS Simulator apps (Xcode, XcodeGen, SwiftPM, Flutter, React Native, Prebuilt) with owned ephemeral simulators, RuntimeMonitor crash guards, 3 composition engines (classic, editorial, blender-3d), contact sheets, and 12-gate SHA-256 release seals.
---

# appstore-screenshot-kit

범용 iOS 앱스토어 스크린샷 결정론 파이프라인과 멀티 엔진 합성 키트입니다.

## 실행 절차

1. **초기 설정 및 프리플라이트**
   ```bash
   python3 -m screenshot_kit init --app-name "MyApp" --bundle-id "com.example.myapp" --adapter xcode
   python3 -m screenshot_kit preflight --config fastlane/screenshot-copy.json
   ```
2. **일회용 격리 시뮬레이터 원본 캡처** (iPhone · iPad 순차 실행, `fcntl` 잠금, 동적 iOS 런타임 해석)
   ```bash
   python3 -m screenshot_kit capture --config fastlane/screenshot-copy.json --device-family iphone
   python3 -m screenshot_kit capture --config fastlane/screenshot-copy.json --device-family ipad --skip-build
   ```
3. **배경 후처리 및 카드 합성** (`classic` · `editorial` · `blender-3d`)
   ```bash
   python3 -m screenshot_kit backgrounds --config fastlane/screenshot-copy.json
   python3 -m screenshot_kit compose --config fastlane/screenshot-copy.json --device-family iphone --design classic
   python3 -m screenshot_kit compose --config fastlane/screenshot-copy.json --device-family ipad --design classic
   ```
4. **컨택트 시트 생성 · 12단계 검증 · 시각 승인 봉인**
   ```bash
   python3 -m screenshot_kit sheets --config fastlane/screenshot-copy.json
   python3 -m screenshot_kit validate --config fastlane/screenshot-copy.json
   # 컨택트 시트 육안 검수 후 봉인:
   python3 -m screenshot_kit approve --config fastlane/screenshot-copy.json --reviewer "owner" --sheets "docs/harness/appstore-screenshots/contact-sheets/ko-iphone.jpg"
   python3 -m screenshot_kit validate --config fastlane/screenshot-copy.json --release
   ```
5. **통합 오케스트레이터 실행** (경계 상한 · JSONL 원장 기록 · `--dry-run` 지원)
   ```bash
   python3 -m screenshot_kit orchestrate --config fastlane/screenshot-copy.json --design classic --dry-run
   ```

## 핵심 원칙

- `fastlane/screenshot-copy.json` 한 파일을 로케일·페이지·카피·규격의 단일 정본으로 사용합니다.
- 앱 내부 UI 픽셀을 다시 그리지 않고(`ui_pixels_repainted: false`), 외부 프레임과 타이포그래피만 합성합니다.
- App Store Connect 업로드는 포함하지 않습니다. 실제 업로드는 별도 사람 승인 후 Fastlane으로 실행합니다.
