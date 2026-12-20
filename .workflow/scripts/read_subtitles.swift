import Foundation
import Vision
import ImageIO

// Local recognition only. Return observations in the same order as input files.
for path in CommandLine.arguments.dropFirst() {
    autoreleasepool {
        let request = VNRecognizeTextRequest()
        request.usesCPUOnly = true
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["zh-Hans", "en-US"]
        request.usesLanguageCorrection = false
        do {
            try VNImageRequestHandler(url: URL(fileURLWithPath: path), options: [:]).perform([request])
            let texts = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
            let bytes = try JSONEncoder().encode(texts)
            print(String(decoding: bytes, as: UTF8.self))
        } catch { print("null") }
    }
}
