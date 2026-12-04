import Foundation
import Vision

struct Row: Encodable {
    let text: String
    let uncertain: Bool
    let box: [Int]
}

do {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    try VNImageRequestHandler(data: data, options: [:]).perform([request])
    let lines = (request.results ?? []).compactMap { observation -> Row? in
        guard let candidate = observation.topCandidates(1).first else { return nil }
        let b = observation.boundingBox
        return Row(text: candidate.string, uncertain: candidate.confidence < 0.8,
                   box: [1-b.maxY, b.minX, 1-b.minY, b.maxX].map { Int(($0*1000).rounded()) })
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(lines))
} catch {
    exit(1)
}
