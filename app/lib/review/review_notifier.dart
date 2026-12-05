import 'dart:async';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api/models.dart';
import '../audio/player.dart';
import '../audio/recorder.dart';
import '../auth/auth.dart';
import '../conversation/conv_notifier.dart' show maxClip, minClip;
import '../home_providers.dart';
import 'review_state.dart';

final reviewProvider =
    NotifierProvider.autoDispose<ReviewNotifier, ReviewState>(
      ReviewNotifier.new,
    );

class ReviewNotifier extends Notifier<ReviewState> {
  Timer? _autoStop;
  bool _starting = false;
  bool _releasedWhileStarting = false;
  bool _stopping = false;
  int _playToken = 0;
  late final ClipRecorder _recorder;
  late final AudioQueue _player;
  late final String _language;

  // Mirrors state.phase: state cannot be read inside onDispose.
  ReviewPhase _phase = ReviewPhase.loading;
  String? _pendingPath;

  @override
  ReviewState build() {
    _recorder = ref.read(clipRecorderProvider);
    _player = ref.read(audioQueueProvider);
    _language = ref.read(practiceLanguageProvider);
    ref.onDispose(() {
      _autoStop?.cancel();
      _player.stop();
      if (_phase == ReviewPhase.recording) _discardRecording();
      // A clip kept for a retry, or still uploading, is not needed any more.
      final p = _pendingPath;
      if (p != null) _delete(p);
    });
    Future.microtask(_load);
    return const ReviewState();
  }

  void _dispatch(ReviewEvent e) {
    final before = state;
    state = reduceReview(state, e);
    _phase = state.phase;
    _pendingPath = state.pending;
    if (state.phase == ReviewPhase.done && before.phase != ReviewPhase.done) {
      // The home card shows how many items are still due.
      ref.invalidate(reviewSummaryProvider(_language));
    }
  }

  Future<void> _load() async {
    try {
      final res = await ref
          .read(apiClientProvider)
          .get('/reviews/due?language=$_language');
      if (!ref.mounted) return;
      final items = (res['items'] as List)
          .map((m) => Mistake.fromJson(m as Map<String, dynamic>))
          .toList();
      _dispatch(ReviewLoaded(items));
      _autoplay();
    } catch (_) {
      if (ref.mounted) _dispatch(const ReviewLoadFailed());
    }
  }

  Future<void> reload() async {
    state = const ReviewState();
    _phase = ReviewPhase.loading;
    await _load();
  }

  // ---- playback --------------------------------------------------------

  void _autoplay() {
    if (state.phase == ReviewPhase.ready) play();
  }

  /// Plays the model audio of the current item.
  Future<void> play() async {
    final url = state.current?.audioUrl;
    if (url == null) return;
    final token = ++_playToken;
    try {
      await _player.stop();
      if (token != _playToken || !ref.mounted) return;
      await _player.play([url]);
    } catch (_) {
      // Playback problems must not block the review.
    }
  }

  // ---- recording -------------------------------------------------------

  Future<void> startRecording() async {
    if (_starting || state.phase != ReviewPhase.ready) return;
    _starting = true;
    _releasedWhileStarting = false;
    try {
      _playToken++;
      await _player.stop();
      final ok = await _recorder.start();
      if (!ref.mounted) {
        if (ok) unawaited(_discardRecording());
        return;
      }
      if (!ok) {
        _dispatch(const ReviewMicDenied());
        return;
      }
      _dispatch(const ReviewRecordStart());
      _autoStop = Timer(maxClip, stopRecording);
    } finally {
      _starting = false;
    }
    if (_releasedWhileStarting) await stopRecording();
  }

  Future<void> stopRecording() async {
    if (_starting) {
      _releasedWhileStarting = true;
      return;
    }
    if (state.phase != ReviewPhase.recording || _stopping) return;
    _stopping = true;
    _autoStop?.cancel();
    final RecordedClip? clip;
    try {
      clip = await _recorder.stop();
    } finally {
      _stopping = false;
    }
    if (!ref.mounted) {
      if (clip != null) _delete(clip.path);
      return;
    }
    if (clip == null || clip.duration < minClip) {
      if (clip != null) _delete(clip.path);
      _dispatch(const ReviewRecordCancel());
      return;
    }
    _dispatch(ReviewRecordStop(clip.path));
    await _send();
  }

  Future<void> retry() async {
    if (state.phase != ReviewPhase.retry) return;
    _dispatch(const ReviewRetry());
    await _send();
  }

  Future<void> _send() async {
    final path = state.pending;
    final item = state.current;
    if (path == null || item == null) return;
    try {
      final j = await ref
          .read(apiClientProvider)
          .upload('/mistakes/${item.id}/review', fields: {}, file: File(path));
      _delete(path);
      if (!ref.mounted) return;
      _dispatch(ReviewGraded(ReviewResult.fromJson(j)));
    } catch (e) {
      if (!ref.mounted) {
        _delete(path);
        return;
      }
      final index = state.index;
      _dispatch(ReviewFailed(e));
      // Only a retryable failure keeps the clip for the resend.
      if (state.phase != ReviewPhase.retry) _delete(path);
      if (state.index != index) _autoplay(); // skipped: next item
    }
  }

  void next() {
    if (state.phase != ReviewPhase.result) return;
    _dispatch(const ReviewNext());
    _autoplay();
  }

  Future<void> _discardRecording() async {
    try {
      final clip = await _recorder.stop();
      if (clip != null) _delete(clip.path);
    } catch (_) {}
  }

  void _delete(String path) {
    try {
      File(path).deleteSync();
    } on FileSystemException {
      // Already gone.
    }
  }
}
