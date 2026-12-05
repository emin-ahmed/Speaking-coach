class User {
  const User({
    required this.id,
    required this.interfaceLanguage,
    required this.levelFr,
    required this.levelEn,
    this.recordingConsentAt,
  });
  final String id;
  final String interfaceLanguage;
  final String levelFr;
  final String levelEn;
  final DateTime? recordingConsentAt;

  factory User.fromJson(Map<String, dynamic> j) => User(
    id: j['id'] as String,
    interfaceLanguage: j['interface_language'] as String,
    levelFr: j['level_fr'] as String,
    levelEn: j['level_en'] as String,
    recordingConsentAt: _date(j['recording_consent_at']),
  );
}

DateTime? _date(Object? v) => v == null ? null : DateTime.parse(v as String);
double? _num(Object? v) => v == null ? null : (v as num).toDouble();

class Pronunciation {
  const Pronunciation({required this.accuracy, required this.fluency});
  final double accuracy;
  final double fluency;

  factory Pronunciation.fromJson(Map<String, dynamic> j) => Pronunciation(
    accuracy: (j['accuracy'] as num).toDouble(),
    fluency: (j['fluency'] as num).toDouble(),
  );
}

Pronunciation? _pron(Object? v) =>
    v == null ? null : Pronunciation.fromJson(v as Map<String, dynamic>);

class Turn {
  const Turn({
    required this.id,
    required this.idx,
    required this.speaker,
    required this.kind,
    required this.text,
    this.audioUrl,
    this.phraseToTry,
    this.invite,
    this.pronunciation,
  });
  final String id;
  final int idx;
  final String speaker;
  final String kind;
  final String text;
  final String? audioUrl;
  final String? phraseToTry;
  final String? invite;
  final Pronunciation? pronunciation;

  factory Turn.fromJson(Map<String, dynamic> j) => Turn(
    id: j['id'] as String,
    idx: j['idx'] as int,
    speaker: j['speaker'] as String,
    kind: j['kind'] as String,
    text: j['text'] as String,
    audioUrl: j['audio_url'] as String?,
    phraseToTry: j['phrase_to_try'] as String?,
    invite: j['invite'] as String?,
    pronunciation: _pron(j['pronunciation']),
  );
}

class PracticeSession {
  const PracticeSession({
    required this.id,
    required this.scenarioId,
    required this.language,
    required this.status,
    required this.startedAt,
    this.endedAt,
    this.scores,
    this.aiCostUsd = 0,
  });
  final String id;
  final String scenarioId;
  final String language;
  final String status;
  final DateTime startedAt;
  final DateTime? endedAt;
  final Map<String, dynamic>? scores;
  final double aiCostUsd;

  factory PracticeSession.fromJson(Map<String, dynamic> j) => PracticeSession(
    id: j['id'] as String,
    scenarioId: j['scenario_id'] as String,
    language: j['language'] as String,
    status: j['status'] as String,
    startedAt: DateTime.parse(j['started_at'] as String),
    endedAt: _date(j['ended_at']),
    scores: j['scores'] as Map<String, dynamic>?,
    aiCostUsd: _num(j['ai_cost_usd']) ?? 0,
  );
}

class SessionStart {
  const SessionStart(this.session, this.turns);
  final PracticeSession session;
  final List<Turn> turns;

  factory SessionStart.fromJson(Map<String, dynamic> j) => SessionStart(
    PracticeSession.fromJson(j['session'] as Map<String, dynamic>),
    (j['turns'] as List)
        .map((t) => Turn.fromJson(t as Map<String, dynamic>))
        .toList(),
  );
}

class Correction {
  const Correction({
    required this.mistakeId,
    required this.corrected,
    required this.category,
    this.original,
    this.reason,
    this.audioUrl,
  });
  final String mistakeId;
  final String? original;
  final String corrected;
  final String? reason;
  final String category;
  final String? audioUrl;

  factory Correction.fromJson(Map<String, dynamic> j) => Correction(
    mistakeId: j['mistake_id'] as String,
    original: j['original'] as String?,
    corrected: j['corrected'] as String,
    reason: j['reason'] as String?,
    category: j['category'] as String,
    audioUrl: j['audio_url'] as String?,
  );
}

class FeedbackResult {
  const FeedbackResult({
    required this.status,
    required this.corrections,
    required this.newWords,
    this.scores,
  });
  final String status;
  final Map<String, dynamic>? scores;
  final List<Correction> corrections;
  final List<String> newWords;

  factory FeedbackResult.fromJson(Map<String, dynamic> j) => FeedbackResult(
    status: j['status'] as String,
    scores: j['scores'] as Map<String, dynamic>?,
    corrections: (j['corrections'] as List)
        .map((c) => Correction.fromJson(c as Map<String, dynamic>))
        .toList(),
    newWords: (j['new_words'] as List).cast<String>(),
  );
}

class Mistake {
  const Mistake({
    required this.id,
    required this.corrected,
    required this.category,
    required this.source,
    required this.status,
    this.original,
    this.explanation,
    this.dueAt,
    this.audioUrl,
    this.sessionId,
  });
  final String id;
  final String? original;
  final String corrected;
  final String? explanation;
  final String category;
  final String source;
  final String status;
  final DateTime? dueAt;
  final String? audioUrl;
  final String? sessionId;

  factory Mistake.fromJson(Map<String, dynamic> j) => Mistake(
    id: j['id'] as String,
    original: j['original'] as String?,
    corrected: j['corrected'] as String,
    explanation: j['explanation'] as String?,
    category: j['category'] as String,
    source: j['source'] as String,
    status: j['status'] as String,
    dueAt: _date(j['due_at']),
    audioUrl: j['audio_url'] as String?,
    sessionId: j['session_id'] as String?,
  );
}

class ReviewResult {
  const ReviewResult({
    required this.said,
    required this.correct,
    required this.status,
    this.dueAt,
    this.pronunciation,
  });
  final String said;
  final bool correct;
  final String status;
  final DateTime? dueAt;
  final Pronunciation? pronunciation;

  factory ReviewResult.fromJson(Map<String, dynamic> j) => ReviewResult(
    said: j['said'] as String,
    correct: j['correct'] as bool,
    status: j['status'] as String,
    dueAt: _date(j['due_at']),
    pronunciation: _pron(j['pronunciation']),
  );
}

class Scenario {
  const Scenario({
    required this.id,
    required this.language,
    required this.title,
    required this.goal,
  });
  final String id;
  final String language;
  final String title;
  final String goal;

  factory Scenario.fromJson(Map<String, dynamic> j) => Scenario(
    id: j['id'] as String,
    language: j['language'] as String,
    title: j['title'] as String,
    goal: j['goal'] as String,
  );
}

class ReviewSummary {
  const ReviewSummary({required this.dueCount, required this.minutes});
  final int dueCount;
  final int minutes;

  factory ReviewSummary.fromJson(Map<String, dynamic> j) => ReviewSummary(
    dueCount: j['due_count'] as int,
    minutes: j['minutes'] as int,
  );
}
