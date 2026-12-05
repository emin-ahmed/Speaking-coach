import '../api/api_client.dart';
import '../api/models.dart';

enum ReviewPhase {
  loading,
  loadFailed,
  empty,
  ready,
  recording,
  sending,
  retry,
  result,
  done,
}

enum ReviewMessage { noSpeech, weakConnection, unavailable, micPermission }

class ReviewState {
  const ReviewState({
    this.phase = ReviewPhase.loading,
    this.items = const [],
    this.index = 0,
    this.pending,
    this.result,
    this.message,
    this.correct = 0,
    this.incorrect = 0,
  });

  final ReviewPhase phase;
  final List<Mistake> items;
  final int index;

  /// Path of the clip being uploaded (kept for a retry).
  final String? pending;
  final ReviewResult? result;
  final ReviewMessage? message;
  final int correct;
  final int incorrect;

  Mistake? get current => index < items.length ? items[index] : null;

  /// `pending`, `result` and `message` are replaced as given (null clears).
  ReviewState copyWith({
    ReviewPhase? phase,
    List<Mistake>? items,
    int? index,
    String? pending,
    ReviewResult? result,
    ReviewMessage? message,
    int? correct,
    int? incorrect,
  }) => ReviewState(
    phase: phase ?? this.phase,
    items: items ?? this.items,
    index: index ?? this.index,
    pending: pending,
    result: result,
    message: message,
    correct: correct ?? this.correct,
    incorrect: incorrect ?? this.incorrect,
  );
}

sealed class ReviewEvent {
  const ReviewEvent();
}

class ReviewLoaded extends ReviewEvent {
  const ReviewLoaded(this.items);
  final List<Mistake> items;
}

class ReviewLoadFailed extends ReviewEvent {
  const ReviewLoadFailed();
}

class ReviewRecordStart extends ReviewEvent {
  const ReviewRecordStart();
}

class ReviewRecordStop extends ReviewEvent {
  const ReviewRecordStop(this.path);
  final String path;
}

/// Recording thrown away (too short).
class ReviewRecordCancel extends ReviewEvent {
  const ReviewRecordCancel();
}

class ReviewMicDenied extends ReviewEvent {
  const ReviewMicDenied();
}

class ReviewGraded extends ReviewEvent {
  const ReviewGraded(this.result);
  final ReviewResult result;
}

class ReviewFailed extends ReviewEvent {
  const ReviewFailed(this.error);
  final Object error;
}

class ReviewRetry extends ReviewEvent {
  const ReviewRetry();
}

class ReviewNext extends ReviewEvent {
  const ReviewNext();
}

ReviewState _advance(ReviewState s) {
  final next = s.index + 1;
  return next >= s.items.length
      ? s.copyWith(phase: ReviewPhase.done, index: s.items.length)
      : s.copyWith(phase: ReviewPhase.ready, index: next);
}

ReviewState _failed(ReviewState s, Object e) {
  ReviewState keep(ReviewMessage m) =>
      s.copyWith(phase: ReviewPhase.ready, message: m);
  if (e is NetworkError || (e is ApiError && e.status == 503)) {
    return s.pending == null
        ? keep(ReviewMessage.weakConnection)
        : s.copyWith(
            phase: ReviewPhase.retry,
            pending: s.pending,
            message: ReviewMessage.weakConnection,
          );
  }
  if (e is ApiError) {
    if (e.status == 422 && e.code == 'no_speech') {
      return keep(ReviewMessage.noSpeech);
    }
    if (e.status == 409 && e.code == 'already_mastered') return _advance(s);
  }
  return keep(ReviewMessage.unavailable);
}

ReviewState reduceReview(ReviewState s, ReviewEvent e) => switch (e) {
  ReviewLoaded() =>
    e.items.isEmpty
        ? s.copyWith(phase: ReviewPhase.empty, items: const [])
        : ReviewState(phase: ReviewPhase.ready, items: e.items),
  ReviewLoadFailed() => s.copyWith(phase: ReviewPhase.loadFailed),
  ReviewRecordStart() => s.copyWith(phase: ReviewPhase.recording),
  ReviewRecordStop() => s.copyWith(phase: ReviewPhase.sending, pending: e.path),
  ReviewRecordCancel() => s.copyWith(phase: ReviewPhase.ready),
  ReviewMicDenied() => s.copyWith(
    phase: ReviewPhase.ready,
    message: ReviewMessage.micPermission,
  ),
  ReviewGraded() => s.copyWith(
    phase: ReviewPhase.result,
    result: e.result,
    correct: s.correct + (e.result.correct ? 1 : 0),
    incorrect: s.incorrect + (e.result.correct ? 0 : 1),
  ),
  ReviewFailed() => _failed(s, e.error),
  ReviewRetry() =>
    s.pending == null
        ? s
        : s.copyWith(phase: ReviewPhase.sending, pending: s.pending),
  ReviewNext() => _advance(s),
};
