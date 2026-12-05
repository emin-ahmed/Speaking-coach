import '../api/api_client.dart';
import '../api/models.dart';

enum Phase { idle, recording, sending, playing, retry, ended }

enum ConvMessage {
  noSpeech,
  weakConnection,
  coachUnavailable,
  audioTooLong,
  micPermission,
  limitDuration,
  limitTurns,
  limitCost,
}

class PendingClip {
  const PendingClip({
    required this.path,
    required this.clientTurnId,
    this.isHelp = false,
  });
  final String path;
  final String clientTurnId;
  final bool isHelp;
}

class ConvState {
  const ConvState({
    this.phase = Phase.idle,
    this.turns = const [],
    this.pending,
    this.message,
    this.scenarioComplete = false,
  });

  final Phase phase;
  final List<Turn> turns;
  final PendingClip? pending;
  final ConvMessage? message;
  final bool scenarioComplete;

  /// `pending` and `message` are replaced as given (null clears them).
  ConvState copyWith({
    Phase? phase,
    List<Turn>? turns,
    PendingClip? pending,
    ConvMessage? message,
    bool? scenarioComplete,
  }) => ConvState(
    phase: phase ?? this.phase,
    turns: turns ?? this.turns,
    pending: pending,
    message: message,
    scenarioComplete: scenarioComplete ?? this.scenarioComplete,
  );
}

sealed class ConvEvent {
  const ConvEvent();
}

class RecordStart extends ConvEvent {
  const RecordStart();
}

class RecordStop extends ConvEvent {
  const RecordStop(this.path, this.clientTurnId, {this.isHelp = false});
  final String path;
  final String clientTurnId;
  final bool isHelp;
}

/// Recording thrown away (too short).
class RecordCancel extends ConvEvent {
  const RecordCancel();
}

class MicDenied extends ConvEvent {
  const MicDenied();
}

class TurnOk extends ConvEvent {
  const TurnOk(this.turns, this.scenarioComplete);
  final List<Turn> turns;
  final bool scenarioComplete;
}

/// A turn that exists only on the device (the hint bubble).
class LocalTurn extends ConvEvent {
  const LocalTurn(this.turn);
  final Turn turn;
}

/// Audio started outside a turn (repeat).
class PlayStarted extends ConvEvent {
  const PlayStarted();
}

class PlaybackDone extends ConvEvent {
  const PlaybackDone();
}

/// A message without a phase change (hint or repeat failed).
class Notice extends ConvEvent {
  const Notice(this.message);
  final ConvMessage message;
}

class Failed extends ConvEvent {
  const Failed(this.error);
  final Object error;
}

class Retry extends ConvEvent {
  const Retry();
}

class End extends ConvEvent {
  const End();
}

ConvState _failed(ConvState s, Object e) {
  if (e is NetworkError) return _weak(s);
  if (e is ApiError) {
    switch ((e.status, e.code)) {
      case (503, 'provider_unavailable') || (409, 'turn_in_progress'):
        return _weak(s);
      case (422, 'no_speech'):
        return _idle(s, ConvMessage.noSpeech);
      case (413, 'audio_too_long'):
        return _idle(s, ConvMessage.audioTooLong);
      case (409, 'session_limit'):
        return s.copyWith(phase: Phase.ended, message: _limitMessage(e.reason));
      case (409, 'session_ended'):
        return s.copyWith(phase: Phase.ended);
    }
  }
  return _idle(s, ConvMessage.coachUnavailable);
}

ConvMessage _limitMessage(String? reason) => switch (reason) {
  'duration' => ConvMessage.limitDuration,
  'turns' => ConvMessage.limitTurns,
  _ => ConvMessage.limitCost,
};

// Without a clip to resend there is nothing to retry: just report it.
ConvState _weak(ConvState s) => s.pending == null
    ? _idle(s, ConvMessage.weakConnection)
    : s.copyWith(
        phase: Phase.retry,
        pending: s.pending,
        message: ConvMessage.weakConnection,
      );

ConvState _idle(ConvState s, ConvMessage m) =>
    s.copyWith(phase: Phase.idle, message: m);

ConvState reduce(ConvState s, ConvEvent e) => switch (e) {
  RecordStart() => s.copyWith(phase: Phase.recording),
  RecordStop() => s.copyWith(
    phase: Phase.sending,
    pending: PendingClip(
      path: e.path,
      clientTurnId: e.clientTurnId,
      isHelp: e.isHelp,
    ),
  ),
  RecordCancel() => s.copyWith(phase: Phase.idle),
  MicDenied() => _idle(s, ConvMessage.micPermission),
  TurnOk() => _turnOk(s, e),
  LocalTurn() => s.copyWith(
    turns: [...s.turns, e.turn],
    pending: s.pending,
    message: s.message,
  ),
  PlayStarted() => s.copyWith(phase: Phase.playing),
  PlaybackDone() =>
    s.phase == Phase.playing
        ? s.copyWith(phase: s.scenarioComplete ? Phase.ended : Phase.idle)
        : s,
  Notice() => s.copyWith(
    phase: s.phase,
    pending: s.pending,
    message: e.message,
  ),
  Failed() => _failed(s, e.error),
  Retry() =>
    s.pending == null
        ? s
        : s.copyWith(phase: Phase.sending, pending: s.pending),
  End() => s.copyWith(phase: Phase.ended),
};

ConvState _turnOk(ConvState s, TurnOk e) {
  final hasAudio = e.turns.isNotEmpty && e.turns.last.audioUrl != null;
  final complete = s.scenarioComplete || e.scenarioComplete;
  return s.copyWith(
    turns: [...s.turns, ...e.turns],
    scenarioComplete: complete,
    phase: hasAudio ? Phase.playing : (complete ? Phase.ended : Phase.idle),
  );
}
