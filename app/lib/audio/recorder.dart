import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

class RecordedClip {
  const RecordedClip(this.path, this.duration);
  final String path;
  final Duration duration;
}

abstract class ClipRecorder {
  /// Starts recording. Returns false when the microphone is not allowed.
  Future<bool> start();

  /// Stops and returns the clip, or null if nothing was recorded.
  Future<RecordedClip?> stop();

  Future<void> dispose();
}

/// Mono 16 kHz AAC at 32 kbps keeps a 60 s clip well under 1 MB.
const recordConfig = RecordConfig(
  encoder: AudioEncoder.aacLc,
  sampleRate: 16000,
  numChannels: 1,
  bitRate: 32000,
);

class RecordClipRecorder implements ClipRecorder {
  final AudioRecorder _rec = AudioRecorder();
  final Stopwatch _clock = Stopwatch();
  bool _granted = false;

  @override
  Future<bool> start() async {
    // Once granted, never ask again; a denial is re-checked on the next try.
    if (!_granted) _granted = await _rec.hasPermission();
    if (!_granted) return false;
    final dir = await getTemporaryDirectory();
    final path =
        '${dir.path}/clip_${DateTime.now().microsecondsSinceEpoch}.m4a';
    await _rec.start(recordConfig, path: path);
    _clock
      ..reset()
      ..start();
    return true;
  }

  @override
  Future<RecordedClip?> stop() async {
    _clock.stop();
    final path = await _rec.stop();
    if (path == null) return null;
    return RecordedClip(path, _clock.elapsed);
  }

  @override
  Future<void> dispose() async {
    if (await _rec.isRecording()) {
      final path = await _rec.stop();
      if (path != null) File(path).delete().ignore();
    }
    await _rec.dispose();
  }
}

final clipRecorderProvider = Provider<ClipRecorder>((ref) {
  final r = RecordClipRecorder();
  ref.onDispose(r.dispose);
  return r;
});
