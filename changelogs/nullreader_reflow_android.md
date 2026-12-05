# Null Reader Reflow changelog

Current version: `0.2.0`. The app is in `nullreader-reflow-android/`; its version is `appVersion` in `nullreader-reflow-android/app/build.gradle.kts`. Newest entries first.

## 0.2.0 (2026-12-04)

The result provider now builds on `ClosedProvider.kt` (the shared "closed" content provider, an exact copy of the other apps'); behaviour is unchanged.

## 0.1.0 (2026-12-02)

First version: the optional helper that gives Null Reader Mobile 0.5.0 its PDF **Reflow**.

- **What it is.** A small separate app, package `io.github.kd8pgk.nullreader.reflow`, with its own `debug.keystore`. It has **no permissions at all, no network, no storage access and no list of anything**. Opening it shows what it is and whether Android System WebView is new enough (120 or newer). Everything else happens when Null Reader Mobile asks.
- **Only Null Reader may ask** (`ReflowActivity`, `Caller.kt`, `Signer.kt`). The request must come from a started-for-result launch by `io.github.kd8pgk.nullreader`, signed with the key this build expects, and carry that app's `content://io.github.kd8pgk.nullreader.pdf/book` address. Anything else is closed at once, with no screen. It is not reachable by an implicit intent and exports nothing else.
- **pdf.js 6.5.438** (Mozilla, Apache 2.0, `LICENSE.pdfjs`) is bundled in `assets/pdfjs/`, the same files and `MANIFEST.json` as Null Reader (`ci/check_repo.py` fails a copy that differs, and a test checks every file's SHA-256 against the manifest). The owner approved this one library, vendored, used only here (2026-12-02). The reflow rules are the desktop `reflow.js`, an exact copy.
- **A closed page** (`ReflowActivity`, `Routes.kt`). The WebView loads one page from a made-up address (`https://reflow.invalid/`), whose requests are answered from the app's own files by `shouldInterceptRequest`; anything else gets an empty 404. No file or content access, one window, JavaScript only for that page, no storage, no cache, and a Content-Security-Policy of `default-src 'none'` plus its own scripts, worker, wasm and data. The page talks to the app through one small bridge (`pages`, `title`, `progress`, `line`, `done`, `fail`) whose lines are checked before they are written (`Lines.kt`: one JSON object, no line breaks, 64 KB at most, 500000 lines).
- **Nothing kept** (`Work.kt`, `ResultProvider.kt`). The PDF is copied into the app's private cache, the paragraphs are written to one file there, and both are removed when the work ends; the result file is handed over once, through a pipe, and deleted as it is read. Anything left by a crash is swept at the next start.
- **Messages back:** `empty` (no text, a scanned PDF), `password`, `unreadable`, `toolong` (over 5000 pages) and `webview` (too old).
- **Tests.** Asset routes (nothing outside the app's files is served, no path tricks), content types, the page policy, accepted lines, error codes, who may ask, WebView versions and the pdf.js hashes. `test/engine-check.js` (not in CI; needs Playwright) runs the page in headless Chromium against sample PDFs with a stand-in bridge and checks headings, paragraphs, places, progress and the empty and unreadable answers.
- **Not tested here:** the page inside a real Android WebView (worker loading through `shouldInterceptRequest` in particular) and the launch between the two apps on a phone; the build checks that everything compiles and lints.
