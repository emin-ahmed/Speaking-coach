import '../api/api_client.dart';
import '../api/models.dart';

enum SaveOutcome { saved, tooLong, failed }

/// The text a long-press on this bubble saves to the notebook, if any:
/// a practice turn saves its text, a coach help answer its phrase to try.
/// Local hint bubbles have no server turn id, so they cannot be saved.
String? savableText(Turn t) {
  if (t.kind == 'practice') return t.text;
  if (t.kind == 'help' && t.idx >= 0) return t.phraseToTry;
  return null;
}

/// `POST /mistakes`: 201 (new) and 200 (already saved) both count.
Future<SaveOutcome> savePhrase(ApiClient api, Turn turn) async {
  final text = savableText(turn);
  if (text == null) return SaveOutcome.failed;
  try {
    await api.post('/mistakes', body: {'turn_id': turn.id, 'text': text});
    return SaveOutcome.saved;
  } on ApiError catch (e) {
    return e.status == 422 && e.code == 'bad_request'
        ? SaveOutcome.tooLong
        : SaveOutcome.failed;
  } on NetworkError {
    return SaveOutcome.failed;
  }
}
