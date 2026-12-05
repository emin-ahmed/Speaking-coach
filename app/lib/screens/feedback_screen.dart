import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../l10n/app_localizations.dart';

/// Placeholder; replaced in a later task.
class FeedbackScreen extends StatelessWidget {
  const FeedbackScreen({super.key, required this.sessionId, this.initial});
  final String sessionId;

  /// Result of `/end`, passed by the router via `extra`.
  final FeedbackResult? initial;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(AppLocalizations.of(context).feedbackTitle)),
    );
  }
}
