import 'dart:async';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../audio/player.dart';
import '../audio/recorder.dart';
import '../auth/auth.dart';
import 'conv_state.dart';

const maxClip = Duration(seconds: 60);
const minClip = Duration(milliseconds: 500);

/// Family key: only the session id counts for equality.
class ConvArgs {
  const ConvArgs(this.sessionId, [this.initialTurns = const []]);
  final String sessionId;
  final List<Turn> initialTurns;

  @override
  bool operator ==(Object other) =>
      other is ConvArgs && other.sessionId == sessionId;

  @override
  int get hashCode => sessionId.hashCode;
}

final convProvider = NotifierProvider.autoDispose
    .family<ConvNotifier, ConvState, ConvArgs>(ConvNotifier.new);

class ConvNotifier extends Notifier<ConvState> {
  ConvNotifier(this.args);
  final ConvArgs args;

  static const _uuid = Uuid();
  Timer? _autoStop;
  bool _starting = false;
  bool _releasedWhileStarting = false;
  bool _stopping = false;
  bool _recordingForHelp = false;
  int _playToken = 0;
  int _hintCount = 0;
  Future<FeedbackResult>? _ending;

  String get _base => '/sessions/${args.sessionId}';
  late final ClipRecorder _recorder;
  late final AudioQueue _player;

  @override
  ConvState build() {
    _recorder = ref.read(clipRecorderProvider);
    _player = ref.read(audioQueueProvider);
    // Leaving the screen: stop everything, upload nothing.
    ref.onDispose(() {
      _autoStop?.cancel();
      _player.stop();
      if (_phase == Phase.recording) _discardRecording();
      // A clip waiting for "Réessayer" is never resent once the screen is gone.
      if (_phase == Phase.retry && _pendingPath != null) {
        _delete(_pendingPath!);
      }
    });
    final turns = args.initialTurns;
    final opening = turns.isEmpty ? null : turns.last.audioUrl;
    if (opening != null) {
      Future.microtask(() => _play([opening]));
    }
    return ConvState(
      turns: turns,
      phase: opening == null ? Phase.idle : Phase.playing,
    );
  }

  // Mirrors state.phase: state cannot be read inside onDispose.
  Phase _phase = Phase.idle;

  // Mirrors state.pending, for the same reason.
  String? _pendingPath;

  void _dispatch(ConvEvent e) {
    state = reduce(state, e);
    _phase = state.phase;
    _pendingPath = state.pending?.path;
  }

  Future<void> _discardRecording() async {
    try {
      final clip = await _recorder.stop();
      if (clip != null) _delete(clip.path);
    } catch (_) {}
  }

  Future<void> _play(List<String> urls) async {
    final token = ++_playToken;
    try {
      await _player.play(urls);
    } catch (_) {
      // Playback problems are not worth blocking the lesson for.
    }
    // A stopped or replaced playback must not end the current one.
    if (ref.mounted && token == _playToken) _dispatch(const PlaybackDone());
  }

  // ---- recording -------------------------------------------------------

  Future<void> startRecording({bool help = false}) async {
    if (_starting) return;
    if (state.phase != Phase.idle && state.phase != Phase.playing) return;
    _starting = true;
    _releasedWhileStarting = false;
    try {
      if (state.phase == Phase.playing) await _player.stop();
      final ok = await _recorder.start();
      if (!ref.mounted) {
        // Left the screen while the mic was starting: do not leave it on.
        if (ok) unawaited(_discardRecording());
        return;
      }
      if (!ok) {
        _dispatch(const MicDenied());
        return;
      }
      _recordingForHelp = help;
      _dispatch(const RecordStart());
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
    if (state.phase != Phase.recording || _stopping) return;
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
      _dispatch(const RecordCancel());
      return;
    }
    _dispatch(RecordStop(clip.path, _uuid.v4(), isHelp: _recordingForHelp));
    await _send();
  }

  Future<void> retry() async {
    if (state.phase != Phase.retry) return;
    _dispatch(const Retry());
    await _send();
  }

  Future<void> _send() async {
    final clip = state.pending;
    if (clip == null) return;
    try {
      final api = ref.read(apiClientProvider);
      final fields = {'client_turn_id': clip.clientTurnId};
      final file = File(clip.path);
      final TurnOk ok;
      if (clip.isHelp) {
        final j = await api.upload('$_base/help', fields: fields, file: file);
        ok = TurnOk([_turn(j['question']), _turn(j['answer'])], false);
      } else {
        final j = await api.upload('$_base/turns', fields: fields, file: file);
        ok = TurnOk([
          _turn(j['learner']),
          _turn(j['coach']),
        ], (j['scenario_complete'] as bool?) ?? false);
      }
      _delete(clip.path);
      if (!ref.mounted) return;
      _dispatch(ok);
      if (state.phase == Phase.playing) await _play([ok.turns.last.audioUrl!]);
    } catch (e) {
      if (!ref.mounted) {
        _delete(clip.path);
        return;
      }
      _dispatch(Failed(e));
      // Only a retryable failure keeps the clip for the resend.
      if (state.phase != Phase.retry) _delete(clip.path);
    }
  }

  // ---- typed help, hint, repeat ---------------------------------------

  /// Returns null on success, otherwise the error (the sheet shows it).
  Future<Object?> sendTypedHelp(String text, String clientTurnId) async {
    if (state.phase != Phase.idle && state.phase != Phase.playing) {
      return StateError('busy');
    }
    try {
      if (state.phase == Phase.playing) await _player.stop();
      final j = await ref
          .read(apiClientProvider)
          .upload(
            '$_base/help',
            fields: {'client_turn_id': clientTurnId, 'text': text},
          );
      if (!ref.mounted) return null;
      final ok = TurnOk([_turn(j['question']), _turn(j['answer'])], false);
      _dispatch(ok);
      if (state.phase == Phase.playing) await _play([ok.turns.last.audioUrl!]);
      return null;
    } catch (e) {
      _sideFailure(e);
      return e;
    }
  }

  Future<void> hint() async {
    if (state.phase != Phase.idle) return;
    try {
      final j = await ref.read(apiClientProvider).post('$_base/hint');
      if (!ref.mounted) return;
      // Shown as a help bubble: Arabic gloss, with the French phrase to try.
      _dispatch(
        LocalTurn(
          Turn(
            id: 'hint-${_hintCount++}',
            idx: -1,
            speaker: 'coach',
            kind: 'help',
            text: j['gloss'] as String,
            phraseToTry: j['hint'] as String,
          ),
        ),
      );
    } catch (e) {
      _sideFailure(e);
    }
  }

  Future<void> repeat() async {
    if (state.phase != Phase.idle && state.phase != Phase.playing) return;
    try {
      final j = await ref.read(apiClientProvider).post('$_base/repeat');
      if (!ref.mounted) return;
      if (state.phase == Phase.playing) await _player.stop();
      _dispatch(const PlayStarted());
      await _play([j['audio_url'] as String]);
    } catch (e) {
      _sideFailure(e);
    }
  }

  void _sideFailure(Object e) {
    if (!ref.mounted) return;
    if (e is ApiError && e.status == 404 && e.code == 'nothing_to_repeat') {
      return;
    }
    if (e is ApiError && e.status == 409) {
      _dispatch(Failed(e));
    } else if (e is NetworkError) {
      _dispatch(const Notice(ConvMessage.weakConnection));
    } else {
      _dispatch(const Notice(ConvMessage.coachUnavailable));
    }
  }

  // ---- ending ----------------------------------------------------------

  /// The user pressed "Terminer".
  Future<void> finish() async {
    if (state.phase == Phase.ended) return;
    await _player.stop();
    if (state.phase == Phase.recording) {
      _autoStop?.cancel();
      final clip = await _recorder.stop();
      if (clip != null) _delete(clip.path);
    }
    if (state.phase == Phase.retry && state.pending != null) {
      _delete(state.pending!.path);
    }
    if (ref.mounted) _dispatch(const End());
  }

  /// Idempotent on the server; shared while a call is in flight.
  Future<FeedbackResult> endSession() {
    return _ending ??= () async {
      try {
        final j = await ref
            .read(apiClientProvider)
            .post('$_base/end', timeout: longTimeout);
        return FeedbackResult.fromJson(j);
      } finally {
        _ending = null;
      }
    }();
  }

  Turn _turn(Object? j) => Turn.fromJson(j as Map<String, dynamic>);

  void _delete(String path) {
    try {
      File(path).deleteSync();
    } on FileSystemException {
      // Already gone.
    }
  }
}
