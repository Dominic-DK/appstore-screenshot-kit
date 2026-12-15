#if DEBUG && targetEnvironment(simulator)
import Foundation

/// Drop-in deterministic screenshot mode helper for SwiftUI / UIKit apps.
/// - Activates only in DEBUG simulator builds (never compiled into App Store binaries).
/// - Blocks all external network traffic via URLProtocol and returns local fixture JSON.
/// - Writes a machine-verifiable `screenshot-receipt.json` checked by `appstore-screenshot-kit validate`.
public enum ScreenshotKitFixture {
    public static var enabled: Bool {
        ProcessInfo.processInfo.arguments.contains("-screenshotMode")
    }

    public static var route: String {
        value(after: "-screenshotRoute") ?? "home"
    }

    public static var locale: String {
        value(after: "-screenshotLocale") ?? Locale.preferredLanguages.first ?? "en-US"
    }

    private static let lock = NSLock()
    private static var recordedRequests: [[String: String]] = []
    private static var fixtureResponses: [String: Any] = [:]
    private static var allowedHost: String = "screenshot.local.invalid"
    private static var receiptURL: URL?

    public static func bootstrap(
        appGroupIdentifier: String? = nil,
        fixtureFilename: String = "screenshot-fixture.json",
        receiptFilename: String = "screenshot-receipt.json",
        fixtureHost: String = "screenshot.local.invalid"
    ) {
        guard enabled else { return }
        allowedHost = fixtureHost
        URLCache.shared.removeAllCachedResponses()
        URLProtocol.registerClass(ScreenshotKitOfflineProtocol.self)

        let container: URL
        if let group = appGroupIdentifier,
           let groupURL = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group) {
            container = groupURL
        } else {
            container = FileManager.default.temporaryDirectory
        }

        receiptURL = container.appendingPathComponent(receiptFilename)
        let fixturePath = container.appendingPathComponent(fixtureFilename)
        if let data = try? Data(contentsOf: fixturePath),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let responses = obj["responses"] as? [String: Any] {
            fixtureResponses = responses
        }
        writeReceipt(ready: false)
    }

    public static func markReady(nativeViewName: String = "RootView") {
        guard enabled else { return }
        writeReceipt(ready: true, nativeViewName: nativeViewName)
    }

    static func respond(to request: URLRequest) -> (Int, Data) {
        let method = request.httpMethod ?? "GET"
        let host = request.url?.host ?? ""
        let path = request.url?.path ?? ""
        let permitted = (host == allowedHost && method == "GET")
        let payload = permitted ? fixtureResponses[path] : nil

        lock.lock()
        recordedRequests.append([
            "method": method,
            "host": host,
            "path": path,
            "outcome": payload == nil ? "blocked" : "fixture",
        ])
        lock.unlock()

        let status = payload == nil ? 403 : 200
        let body = payload ?? ["error": "SCREENSHOT_NETWORK_BLOCKED"]
        let data = (try? JSONSerialization.data(withJSONObject: body)) ?? Data()
        return (status, data)
    }

    private static func writeReceipt(ready: Bool, nativeViewName: String = "RootView") {
        guard let url = receiptURL else { return }
        lock.lock()
        let requestsSnapshot = recordedRequests
        lock.unlock()

        let receipt: [String: Any] = [
            "fixtureVersion": 1,
            "locale": locale,
            "page": route,
            "nativeViews": nativeViewName,
            "ready": ready,
            "bundleIdentifier": Bundle.main.bundleIdentifier ?? "",
            "preferredLocalizations": Bundle.main.preferredLocalizations,
            "requests": requestsSnapshot,
            "simulator": true,
        ]
        if let data = try? JSONSerialization.data(withJSONObject: receipt, options: [.sortedKeys]) {
            try? data.write(to: url, options: .atomic)
        }
    }

    private static func value(after flag: String) -> String? {
        let args = ProcessInfo.processInfo.arguments
        guard let idx = args.firstIndex(of: flag), args.indices.contains(idx + 1) else {
            return nil
        }
        return args[idx + 1]
    }
}

final class ScreenshotKitOfflineProtocol: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let (status, data) = ScreenshotKitFixture.respond(to: request)
        let response = HTTPURLResponse(
            url: request.url ?? URL(string: "https://screenshot.local.invalid")!,
            statusCode: status,
            httpVersion: "HTTP/1.1",
            headerFields: ["Content-Type": "application/json", "Cache-Control": "no-store"]
        )!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: data)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}
#endif
