import 'dart:typed_data';

class CopilotVoiceRecorder {
  bool get supported => false;
  bool get recording => false;

  Future<void> start() async {
    throw UnsupportedError('Voice recording is available in supported browsers');
  }

  Future<({Uint8List bytes, String mimeType})?> stop() async => null;

  void dispose() {}
}
