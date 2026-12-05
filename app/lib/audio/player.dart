import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:just_audio/just_audio.dart';

abstract class AudioQueue {
  /// Plays the urls in order. Completes when done or when [stop] is called.
  Future<void> play(List<String> urls);

  Future<void> stop();

  Future<void> dispose();
}

class JustAudioQueue implements AudioQueue {
  final AudioPlayer _player = AudioPlayer();
  int _generation = 0;

  @override
  Future<void> play(List<String> urls) async {
    final gen = ++_generation;
    for (final url in urls) {
      if (gen != _generation) return;
      await _player.setUrl(url);
      // Completes at the end of the track, or when stop() is called.
      await _player.play();
    }
  }

  @override
  Future<void> stop() async {
    _generation++;
    await _player.stop();
  }

  @override
  Future<void> dispose() => _player.dispose();
}

final audioQueueProvider = Provider<AudioQueue>((ref) {
  final p = JustAudioQueue();
  ref.onDispose(p.dispose);
  return p;
});
