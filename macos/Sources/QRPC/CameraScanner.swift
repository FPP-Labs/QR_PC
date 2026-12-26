import AVFoundation
import CoreImage
import Foundation

// A single serial queue owns the session, its configuration, and all sample callbacks.
// Only immutable snapshots leave the queue, never a borrowed camera pixel buffer.
final class CameraScanner: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate, @unchecked Sendable {
    struct Frame: Sendable {
        let image: CGImage
        let results: [ScanResult]
    }

    private let queue = DispatchQueue(label: "io.github.fpp-labs.QRPC.camera", qos: .userInitiated)
    private let session = AVCaptureSession()
    private let context = CIContext()
    private var lastFrameTime: TimeInterval = 0
    private var continuation: AsyncThrowingStream<Frame, Error>.Continuation?

    func frames() async throws -> AsyncThrowingStream<Frame, Error> {
        try Task.checkCancellation()
        guard Bundle.main.object(forInfoDictionaryKey: "NSCameraUsageDescription") != nil else {
            throw QRScannerError.decodeFailed("Launch QR PC.app to scan with the camera.")
        }
        guard await AVCaptureDevice.requestAccess(for: .video) else {
            throw QRScannerError.decodeFailed("Enable camera access in System Settings → Privacy & Security → Camera.")
        }
        try Task.checkCancellation()
        return AsyncThrowingStream(bufferingPolicy: .bufferingNewest(1)) { continuation in
            queue.async {
                self.continuation = continuation
                do {
                    try self.startSession()
                } catch {
                    self.finish(error)
                }
            }
        }
    }

    func stop() {
        queue.async { self.finish() }
    }

    private func startSession() throws {
        guard let device = AVCaptureDevice.default(for: .video) else {
            throw QRScannerError.decodeFailed("No camera found. Connect a camera and try again.")
        }
        let input = try AVCaptureDeviceInput(device: device)
        let output = AVCaptureVideoDataOutput()
        output.alwaysDiscardsLateVideoFrames = true
        output.setSampleBufferDelegate(self, queue: queue)
        if session.canSetSessionPreset(.hd1280x720) { session.sessionPreset = .hd1280x720 }
        guard session.canAddInput(input) else { throw QRScannerError.decodeFailed("Camera input unavailable.") }
        session.addInput(input)
        guard session.canAddOutput(output) else { throw QRScannerError.decodeFailed("Camera output unavailable.") }
        session.addOutput(output)
        NotificationCenter.default.addObserver(self, selector: #selector(sessionFailed),
                                               name: AVCaptureSession.runtimeErrorNotification, object: session)
        session.startRunning()
        guard session.isRunning else { throw QRScannerError.decodeFailed("Could not start the camera.") }
    }

    @objc private func sessionFailed(_ notification: Notification) {
        queue.async { self.finish(QRScannerError.decodeFailed("Camera interrupted. Reconnect it and try again.")) }
    }

    private func finish(_ error: Error? = nil) {
        NotificationCenter.default.removeObserver(self)
        continuation?.finish(throwing: error)
        continuation = nil
        if session.isRunning { session.stopRunning() }
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sample: CMSampleBuffer, from connection: AVCaptureConnection) {
        let now = ProcessInfo.processInfo.systemUptime
        guard let continuation, now - lastFrameTime >= 0.1,
              let buffer = CMSampleBufferGetImageBuffer(sample) else { return }
        lastFrameTime = now
        let frame = CIImage(cvPixelBuffer: buffer)
        guard let image = context.createCGImage(frame, from: frame.extent) else { return }
        do {
            let results = try QRScanner.decode(cgImage: image)
            continuation.yield(Frame(image: image, results: results))
            if !results.isEmpty { finish() }
        } catch {
            finish(error)
        }
    }
}
