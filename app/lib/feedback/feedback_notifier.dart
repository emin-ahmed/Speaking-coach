import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../auth/auth.dart';

/// Polling cadence: every 2 s for up to 30 s while the status is `ended`.
const pollEvery = Duration(seconds: 2);
const maxPolls = 15;

/// Family key: only the session id counts for equality.
class FeedbackArgs {
  const FeedbackArgs(this.sessionId, [this.initial]);
  final String sessionId;
  final FeedbackResult? initial;

  @override
  bool operator ==(Object other) =>
      other is FeedbackArgs && other.sessionId == sessionId;

  @override
  int get hashCode => sessionId.hashCode;
}

class FeedbackState {
  const FeedbackState({
    this.result,
    this.loading = true,
    this.error = false,
    this.timedOut = false,
  });
  final FeedbackResult? result;
  final bool loading;

  /// The first load or a retry failed (network or server).
  final bool error;

  /// Still `ended` after the polling window.
  final bool timedOut;

  String? get status => result?.status;
}

final feedbackProvider = NotifierProvider.autoDispose
    .family<FeedbackNotifier, FeedbackState, FeedbackArgs>(
      FeedbackNotifier.new,
    );

class FeedbackNotifier extends Notifier<FeedbackState> {
  FeedbackNotifier(this.args);
  final FeedbackArgs args;

  Timer? _timer;
  int _polls = 0;
  bool _fetching = false;

  String get _path => '/sessions/${args.sessionId}/feedback';

  @override
  FeedbackState build() {
    ref.onDispose(() => _timer?.cancel());
    final initial = args.initial;
    if (initial == null) {
      Future.microtask(_load);
      return const FeedbackState();
    }
    Future.microtask(() => _handle(initial));
    return FeedbackState(result: initial, loading: false);
  }

  Future<FeedbackResult?> _call(
    Future<Map<String, dynamic>> Function() f,
  ) async {
    try {
      final j = await f();
      return FeedbackResult.fromJson(j);
    } catch (_) {
      return null;
    }
  }

  Future<void> _load() async {
    final prev = state.result;
    state = FeedbackState(result: prev);
    final r = await _call(() => ref.read(apiClientProvider).get(_path));
    if (!ref.mounted) return;
    if (r == null) {
      state = FeedbackState(result: prev, loading: false, error: true);
      return;
    }
    _handle(r);
  }

  void _handle(FeedbackResult r) {
    state = FeedbackState(result: r, loading: false);
    _timer?.cancel();
    if (r.status == 'ended') {
      _polls = 0;
      _timer = Timer.periodic(pollEvery, (_) => _poll());
    }
  }

  Future<void> _poll() async {
    if (_fetching) return;
    _fetching = true;
    try {
      _polls++;
      final r = await _call(() => ref.read(apiClientProvider).get(_path));
      if (!ref.mounted) return;
      if (r != null && r.status != 'ended') {
        _handle(r);
      } else if (_polls >= maxPolls) {
        _timer?.cancel();
        state = FeedbackState(
          result: state.result,
          loading: false,
          timedOut: true,
        );
      }
    } finally {
      _fetching = false;
    }
  }

  /// "Actualiser" after the polling window ran out, or a failed load.
  Future<void> refresh() => _load();

  /// "Réessayer" on `feedback_failed`.
  Future<void> regenerate() async {
    final prev = state.result;
    state = FeedbackState(result: prev);
    var notRetryable = false;
    final r = await _call(() async {
      try {
        return await ref
            .read(apiClientProvider)
            .post(_path, timeout: longTimeout);
      } on ApiError catch (e) {
        // The server already produced it (our first request only timed out):
        // read the result instead of failing again.
        notRetryable = e.status == 409 && e.code == 'feedback_not_retryable';
        rethrow;
      }
    });
    if (!ref.mounted) return;
    if (notRetryable) return _load();
    if (r == null) {
      state = FeedbackState(result: prev, loading: false, error: true);
      return;
    }
    _handle(r);
  }
}
