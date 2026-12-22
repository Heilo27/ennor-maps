import Foundation
import WebKit

enum MiddleEarth {
    static let scheme = "middleearth"
    static let startURL = URL(string: "\(scheme)://app/index.html")!

    static let mimeTypes: [String: String] = [
        "html": "text/html; charset=utf-8",
        "js": "text/javascript; charset=utf-8",
        "mjs": "text/javascript; charset=utf-8",
        "css": "text/css; charset=utf-8",
        "json": "application/json",
        "geojson": "application/json",
        "pbf": "application/x-protobuf",
        "png": "image/png",
        "webp": "image/webp",
        "jpg": "image/jpeg",
        "svg": "image/svg+xml",
        "txt": "text/plain; charset=utf-8",
        "ico": "image/x-icon",
        "woff2": "font/woff2",
    ]

    enum Route {
        case inApp
        case external
        case blocked
    }

    static func route(for url: URL) -> Route {
        switch url.scheme {
        case scheme, "about", "blob", "data": return .inApp
        case "http", "https", "mailto": return .external
        default: return .blocked
        }
    }

    static func webRoot(environment: [String: String]) -> URL {
        environment["MEMAP_WEB"].map { URL(fileURLWithPath: $0) }
            ?? Bundle.main.resourceURL!.appendingPathComponent("web")
    }

    static func makeConfiguration(environment: [String: String]) -> WKWebViewConfiguration {
        let log = RequestLog(path: environment["MEMAP_LOG"])
        let config = WKWebViewConfiguration()
        config.setURLSchemeHandler(SchemeHandler(root: webRoot(environment: environment), log: log), forURLScheme: scheme)
        if environment["MEMAP_LOG"] != nil {
            let capture = WKUserScript(source: consoleCaptureSource, injectionTime: .atDocumentStart, forMainFrameOnly: false)
            config.userContentController.addUserScript(capture)
            config.userContentController.add(ConsoleLogHandler(log: log), name: consoleHandlerName)
        }
        return config
    }

    static func runSelfTest(on webView: WKWebView, environment: [String: String]) {
        guard let scriptPath = environment["MEMAP_SELFTEST"], let outPath = environment["MEMAP_SELFTEST_OUT"] else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
            guard let script = try? String(contentsOfFile: scriptPath, encoding: .utf8) else { return }
            webView.callAsyncJavaScript(script, arguments: [:], in: nil, in: .page) { result in
                switch result {
                case .success(let value):
                    try? "\(value)".write(toFile: outPath, atomically: true, encoding: .utf8)
                case .failure(let error):
                    try? "ERROR \(error)".write(toFile: outPath, atomically: true, encoding: .utf8)
                }
            }
        }
    }

    private static let consoleHandlerName = "memapConsole"

    private static let consoleCaptureSource = """
    (function () {
      var post = function (kind, args) {
        try {
          var text = args.map(function (a) {
            if (typeof a === "string") return a;
            if (a && a.stack) return a.stack;
            try { return JSON.stringify(a); } catch (e) { return String(a); }
          }).join(" ");
          window.webkit.messageHandlers.\(consoleHandlerName).postMessage(kind + " " + text);
        } catch (e) {}
      };
      ["error", "warn"].forEach(function (level) {
        var original = console[level];
        console[level] = function () {
          post("console." + level, [].slice.call(arguments));
          original.apply(console, arguments);
        };
      });
      window.addEventListener("error", function (e) { post("window.error", [e.message + " " + e.filename + ":" + e.lineno]); });
      window.addEventListener("unhandledrejection", function (e) { post("unhandledrejection", [e.reason]); });
    })();
    """

    private final class ConsoleLogHandler: NSObject, WKScriptMessageHandler {
        let log: RequestLog
        init(log: RequestLog) { self.log = log }
        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            log.write("CONSOLE \(message.body)")
        }
    }

    final class RequestLog {
        private let handle: FileHandle?
        init(path: String?) {
            guard let path else { handle = nil; return }
            FileManager.default.createFile(atPath: path, contents: nil)
            handle = FileHandle(forWritingAtPath: path)
        }
        func write(_ line: String) {
            handle?.write(Data((line + "\n").utf8))
        }
    }

    final class SchemeHandler: NSObject, WKURLSchemeHandler {
        let root: URL
        let log: RequestLog

        init(root: URL, log: RequestLog) {
            self.root = root.standardizedFileURL
            self.log = log
        }

        func webView(_ webView: WKWebView, start urlSchemeTask: WKURLSchemeTask) {
            guard let url = urlSchemeTask.request.url else {
                urlSchemeTask.didFailWithError(URLError(.badURL))
                return
            }
            var path = url.path.removingPercentEncoding ?? url.path
            if path.isEmpty || path.hasSuffix("/") { path += "index.html" }
            let fileURL = root.appendingPathComponent(String(path.dropFirst())).standardizedFileURL
            let inside = fileURL.path.hasPrefix(root.path + "/")
            var isDir: ObjCBool = false
            let exists = inside && FileManager.default.fileExists(atPath: fileURL.path, isDirectory: &isDir) && !isDir.boolValue
            let headers = ["Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"]

            guard exists, let data = try? Data(contentsOf: fileURL, options: .mappedIfSafe) else {
                log.write("404 \(url.absoluteString)")
                let response = HTTPURLResponse(url: url, statusCode: 404, httpVersion: "HTTP/1.1", headerFields: headers)!
                urlSchemeTask.didReceive(response)
                urlSchemeTask.didReceive(Data())
                urlSchemeTask.didFinish()
                return
            }
            log.write("200 \(url.absoluteString)")
            var fields = headers
            fields["Content-Type"] = mimeTypes[fileURL.pathExtension.lowercased()] ?? "application/octet-stream"
            fields["Content-Length"] = String(data.count)
            let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: fields)!
            urlSchemeTask.didReceive(response)
            urlSchemeTask.didReceive(data)
            urlSchemeTask.didFinish()
        }

        func webView(_ webView: WKWebView, stop urlSchemeTask: WKURLSchemeTask) {}
    }
}
