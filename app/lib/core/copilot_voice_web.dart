import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

import 'package:web/web.dart' as web;

class CopilotVoiceRecorder {
  static const int maxBytes = 2 * 1024 * 1024;
  web.MediaRecorder? _recorder;
  web.MediaStream? _stream;
  final List<web.Blob> _chunks = [];
  int _collectedBytes = 0;
  Completer<void>? _stopped;

  bool get supported => true;
  bool get recording => _recorder != null;

  Future<void> start() async {
    if (_recorder != null) return;
    final stream =
        await web.window.navigator.mediaDevices
            .getUserMedia(web.MediaStreamConstraints(audio: true.toJS))
            .toDart;
    final mime =
        web.MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
            ? 'audio/webm;codecs=opus'
            : 'audio/webm';
    final recorder = web.MediaRecorder(
      stream,
      web.MediaRecorderOptions(mimeType: mime),
    );
    _chunks.clear();
    _collectedBytes = 0;
    _stream = stream;
    _recorder = recorder;
    _stopped = Completer<void>();

    recorder.ondataavailable =
        ((web.BlobEvent event) {
          final part = event.data;
          if (part.size > 0 && _collectedBytes + part.size <= maxBytes) {
            _chunks.add(part);
            _collectedBytes += part.size;
          }
        }).toJS;
    recorder.onstop =
        ((web.Event _) {
          if (_stopped != null && !_stopped!.isCompleted) {
            _stopped!.complete();
          }
        }).toJS;
    recorder.start(250);
  }

  Future<({Uint8List bytes, String mimeType})?> stop() async {
    final recorder = _recorder;
    if (recorder == null) return null;
    try {
      if (recorder.state != 'inactive') {
        recorder.stop();
        await _stopped?.future.timeout(
          const Duration(seconds: 3),
          onTimeout: () {},
        );
      }
      final mime =
          recorder.mimeType.isEmpty ? 'audio/webm' : recorder.mimeType;
      final blob = web.Blob(
        _chunks.map((c) => c as JSAny).toList().toJS,
        web.BlobPropertyBag(type: mime),
      );
      final buffer = await blob.arrayBuffer().toDart;
      return (bytes: buffer.toDart.asUint8List(), mimeType: mime);
    } finally {
      _cleanup();
    }
  }

  void _cleanup() {
    final tracks = _stream?.getTracks().toDart ?? const [];
    for (final track in tracks) {
      track.stop();
    }
    _stream = null;
    _recorder = null;
    _chunks.clear();
    _collectedBytes = 0;
    _stopped = null;
  }

  void dispose() => _cleanup();
}
