import 'package:material_ui/material_ui.dart';

import '../l10n/app_localizations.dart';

/// Placeholder; replaced in a later task.
class FeedbackScreen extends StatelessWidget {
  const FeedbackScreen({super.key, required this.sessionId});
  final String sessionId;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(AppLocalizations.of(context).feedbackTitle)),
    );
  }
}
