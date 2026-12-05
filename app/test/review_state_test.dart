import 'package:flutter_test/flutter_test.dart';
import 'package:speaking_coach/api/api_client.dart';
import 'package:speaking_coach/api/models.dart';
import 'package:speaking_coach/review/review_state.dart';

Mistake m(String id) => Mistake(
  id: id,
  corrected: 'phrase $id',
  category: 'grammar',
  source: 'feedback',
  status: 'to_review',
);

ReviewResult res(bool ok, {String said = 'x'}) =>
    ReviewResult(said: said, correct: ok, status: 'to_review');

ReviewState two() =>
    reduceReview(const ReviewState(), ReviewLoaded([m('a'), m('b')]));

ReviewState recorded(ReviewState s) => reduceReview(
  reduceReview(s, const ReviewRecordStart()),
  const ReviewRecordStop('/tmp/c.m4a'),
);

void main() {
  test('empty list gives the empty phase', () {
    final s = reduceReview(const ReviewState(), const ReviewLoaded([]));
    expect(s.phase, ReviewPhase.empty);
  });

  test('loaded list starts on the first item', () {
    final s = two();
    expect(s.phase, ReviewPhase.ready);
    expect(s.current!.id, 'a');
  });

  test('no_speech keeps the same item and shows a message', () {
    final s = reduceReview(
      recorded(two()),
      const ReviewFailed(ApiError(422, 'no_speech')),
    );
    expect(s.phase, ReviewPhase.ready);
    expect(s.current!.id, 'a');
    expect(s.message, ReviewMessage.noSpeech);
    expect(s.pending, isNull);
  });

  test('a wrong answer shows what was said and next moves on', () {
    var s = reduceReview(
      recorded(two()),
      ReviewGraded(res(false, said: 'oops')),
    );
    expect(s.phase, ReviewPhase.result);
    expect(s.result!.said, 'oops');
    expect(s.incorrect, 1);
    s = reduceReview(s, const ReviewNext());
    expect(s.phase, ReviewPhase.ready);
    expect(s.current!.id, 'b');
    expect(s.result, isNull);
  });

  test('the last item goes to done with counts', () {
    var s = recorded(two());
    s = reduceReview(s, ReviewGraded(res(true)));
    s = reduceReview(s, const ReviewNext());
    s = recorded(s);
    s = reduceReview(s, ReviewGraded(res(false)));
    s = reduceReview(s, const ReviewNext());
    expect(s.phase, ReviewPhase.done);
    expect(s.correct, 1);
    expect(s.incorrect, 1);
  });

  test('network error and 503 keep the clip for a retry', () {
    for (final e in <Object>[
      const NetworkError('x'),
      const ApiError(503, 'provider_unavailable'),
    ]) {
      final s = reduceReview(recorded(two()), ReviewFailed(e));
      expect(s.phase, ReviewPhase.retry);
      expect(s.pending, '/tmp/c.m4a');
      expect(s.message, ReviewMessage.weakConnection);
      final r = reduceReview(s, const ReviewRetry());
      expect(r.phase, ReviewPhase.sending);
      expect(r.pending, '/tmp/c.m4a');
    }
  });

  test('already_mastered skips the item without counting it', () {
    var s = reduceReview(
      recorded(two()),
      const ReviewFailed(ApiError(409, 'already_mastered')),
    );
    expect(s.phase, ReviewPhase.ready);
    expect(s.current!.id, 'b');
    expect(s.correct + s.incorrect, 0);
    s = reduceReview(
      recorded(s),
      const ReviewFailed(ApiError(409, 'already_mastered')),
    );
    expect(s.phase, ReviewPhase.done);
  });

  test('other errors keep the item and show a generic message', () {
    final s = reduceReview(
      recorded(two()),
      const ReviewFailed(ApiError(500, 'http_500')),
    );
    expect(s.phase, ReviewPhase.ready);
    expect(s.current!.id, 'a');
    expect(s.message, ReviewMessage.unavailable);
  });
}
