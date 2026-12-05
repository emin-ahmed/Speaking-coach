import 'package:flutter_test/flutter_test.dart' hide Retry;
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/conversation/conv_state.dart';

Turn turn(int idx, String speaker, {String? audio}) => Turn(
  id: 't$idx',
  idx: idx,
  speaker: speaker,
  kind: 'practice',
  text: 'x',
  audioUrl: audio,
);

const clip = PendingClip(path: '/tmp/a.m4a', clientTurnId: 'c1');

ConvState sending() => const ConvState(phase: Phase.sending, pending: clip);

void main() {
  test('RecordStart then RecordStop moves to sending with pending', () {
    var s = reduce(const ConvState(), const RecordStart());
    expect(s.phase, Phase.recording);
    s = reduce(s, const RecordStop('/tmp/a.m4a', 'c1'));
    expect(s.phase, Phase.sending);
    expect(s.pending?.clientTurnId, 'c1');
    expect(s.pending?.isHelp, false);
  });

  test('NetworkError while sending keeps pending for retry', () {
    final s = reduce(sending(), const Failed(NetworkError('x')));
    expect(s.phase, Phase.retry);
    expect(s.message, ConvMessage.weakConnection);
    expect(s.pending?.clientTurnId, 'c1');
  });

  test('Retry goes back to sending with the same pending', () {
    final failed = reduce(sending(), const Failed(NetworkError('x')));
    final s = reduce(failed, const Retry());
    expect(s.phase, Phase.sending);
    expect(s.pending?.clientTurnId, 'c1');
    expect(s.message, isNull);
  });

  for (final e in [
    const ApiError(503, 'provider_unavailable'),
    const ApiError(409, 'turn_in_progress'),
  ]) {
    test('$e keeps pending and asks to retry', () {
      final s = reduce(sending(), Failed(e));
      expect(s.phase, Phase.retry);
      expect(s.message, ConvMessage.weakConnection);
      expect(s.pending?.clientTurnId, 'c1');
    });
  }

  test('no_speech returns to idle and clears pending', () {
    final s = reduce(sending(), const Failed(ApiError(422, 'no_speech')));
    expect(s.phase, Phase.idle);
    expect(s.message, ConvMessage.noSpeech);
    expect(s.pending, isNull);
  });

  test('audio_too_long returns to idle with its message', () {
    final s = reduce(sending(), const Failed(ApiError(413, 'audio_too_long')));
    expect(s.phase, Phase.idle);
    expect(s.message, ConvMessage.audioTooLong);
    expect(s.pending, isNull);
  });

  test('coach_unavailable returns to idle', () {
    final s = reduce(
      sending(),
      const Failed(ApiError(502, 'coach_unavailable')),
    );
    expect(s.phase, Phase.idle);
    expect(s.message, ConvMessage.coachUnavailable);
    expect(s.pending, isNull);
  });

  test('unknown errors never crash and clear pending', () {
    for (final e in [StateError('boom'), const ApiError(500, 'http_500')]) {
      final s = reduce(sending(), Failed(e));
      expect(s.phase, Phase.idle);
      expect(s.message, ConvMessage.coachUnavailable);
      expect(s.pending, isNull);
    }
  });

  test('session_limit and session_ended end the conversation', () {
    for (final code in ['session_limit', 'session_ended']) {
      final s = reduce(sending(), Failed(ApiError(409, code)));
      expect(s.phase, Phase.ended);
    }
  });

  test('session_limit carries its reason as a message', () {
    for (final (reason, message) in [
      ('duration', ConvMessage.limitDuration),
      ('turns', ConvMessage.limitTurns),
      ('cost', ConvMessage.limitCost),
      (null, ConvMessage.limitCost),
    ]) {
      final s = reduce(
        sending(),
        Failed(ApiError(409, 'session_limit', reason)),
      );
      expect(s.phase, Phase.ended);
      expect(s.message, message);
    }
    final ended = reduce(
      sending(),
      Failed(const ApiError(409, 'session_ended')),
    );
    expect(ended.message, isNull);
  });

  test('TurnOk appends turns and plays', () {
    final s = reduce(
      sending(),
      TurnOk([turn(1, 'learner'), turn(2, 'coach', audio: 'u')], false),
    );
    expect(s.phase, Phase.playing);
    expect(s.turns.map((t) => t.idx), [1, 2]);
    expect(s.pending, isNull);
    expect(s.message, isNull);
  });

  test('TurnOk with no coach audio goes straight to idle', () {
    final s = reduce(
      sending(),
      TurnOk([turn(1, 'learner'), turn(2, 'coach')], false),
    );
    expect(s.phase, Phase.idle);
  });

  test('scenarioComplete ends after playback', () {
    var s = reduce(
      sending(),
      TurnOk([turn(1, 'learner'), turn(2, 'coach', audio: 'u')], true),
    );
    expect(s.phase, Phase.playing);
    s = reduce(s, const PlaybackDone());
    expect(s.phase, Phase.ended);
  });

  test('scenarioComplete without audio ends immediately', () {
    final s = reduce(
      sending(),
      TurnOk([turn(1, 'learner'), turn(2, 'coach')], true),
    );
    expect(s.phase, Phase.ended);
  });

  test('PlaybackDone returns to idle', () {
    final s = reduce(
      const ConvState(phase: Phase.playing),
      const PlaybackDone(),
    );
    expect(s.phase, Phase.idle);
  });

  test('End ends the conversation', () {
    expect(reduce(const ConvState(), const End()).phase, Phase.ended);
  });

  test('mic denied and discarded recordings', () {
    final recording = reduce(const ConvState(), const RecordStart());
    expect(
      reduce(recording, const MicDenied()).message,
      ConvMessage.micPermission,
    );
    expect(reduce(recording, const RecordCancel()).phase, Phase.idle);
  });
}
