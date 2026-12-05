import 'package:flutter_test/flutter_test.dart';
import 'package:speaking_coach/api/models.dart';

void main() {
  test('Turn.fromJson handles nulls and absent optional fields', () {
    final t = Turn.fromJson({
      'id': '11111111-1111-1111-1111-111111111111',
      'idx': 2,
      'speaker': 'coach',
      'kind': 'reply',
      'text': 'Bonjour !',
      'audio_url': null,
    });
    expect(t.idx, 2);
    expect(t.audioUrl, isNull);
    expect(t.phraseToTry, isNull);
    expect(t.invite, isNull);
    expect(t.pronunciation, isNull);
  });

  test('Turn.fromJson parses optional fields', () {
    final t = Turn.fromJson({
      'id': 'a',
      'idx': 0,
      'speaker': 'learner',
      'kind': 'speech',
      'text': 'x',
      'audio_url': 'http://a/b.mp3',
      'phrase_to_try': 'Je voudrais',
      'invite': 'Essayez',
      'pronunciation': {'accuracy': 80, 'fluency': 71.5},
    });
    expect(t.audioUrl, 'http://a/b.mp3');
    expect(t.phraseToTry, 'Je voudrais');
    expect(t.pronunciation!.accuracy, 80.0);
    expect(t.pronunciation!.fluency, 71.5);
  });

  test('SessionStart parses session and turns', () {
    final s = SessionStart.fromJson({
      'session': {
        'id': 's1',
        'scenario_id': 'bank',
        'language': 'fr',
        'status': 'active',
        'started_at': '2026-12-04T10:00:00Z',
        'ended_at': null,
        'scores': null,
        'ai_cost_usd': 0,
      },
      'turns': [
        {
          'id': 't',
          'idx': 0,
          'speaker': 'coach',
          'kind': 'reply',
          'text': 'Hi',
          'audio_url': null,
        },
      ],
    });
    expect(s.session.id, 's1');
    expect(s.session.endedAt, isNull);
    expect(s.session.aiCostUsd, 0.0);
    expect(s.turns.single.text, 'Hi');
  });

  test('Feedback, mistake, review result, summary, user parse', () {
    final f = FeedbackResult.fromJson({
      'status': 'done',
      'scores': null,
      'corrections': [
        {
          'mistake_id': 'm',
          'original': null,
          'corrected': 'Je suis allé',
          'reason': null,
          'category': 'grammar',
          'audio_url': null,
        },
      ],
      'new_words': ['banque'],
    });
    expect(f.corrections.single.corrected, 'Je suis allé');
    expect(f.newWords, ['banque']);

    final m = Mistake.fromJson({
      'id': 'm',
      'original': null,
      'corrected': 'c',
      'explanation': null,
      'category': 'grammar',
      'source': 'session',
      'status': 'learning',
      'due_at': '2026-12-05T10:00:00Z',
      'audio_url': null,
      'session_id': null,
    });
    expect(m.dueAt!.year, 2026);

    final r = ReviewResult.fromJson({
      'said': 'x',
      'correct': true,
      'status': 'mastered',
      'due_at': null,
      'pronunciation': null,
    });
    expect(r.correct, isTrue);
    expect(ReviewSummary.fromJson({'due_count': 9, 'minutes': 3}).dueCount, 9);
    expect(
      Scenario.fromJson({
        'id': 'a',
        'language': 'fr',
        'title': 't',
        'goal': 'g',
      }).goal,
      'g',
    );
    expect(
      User.fromJson({
        'id': 'u',
        'interface_language': 'fr',
        'level_fr': 'A1',
        'level_en': 'A1',
        'recording_consent_at': null,
      }).recordingConsentAt,
      isNull,
    );
  });
}
