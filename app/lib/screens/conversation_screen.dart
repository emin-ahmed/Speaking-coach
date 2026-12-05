import 'package:material_ui/material_ui.dart';

import '../api/models.dart';
import '../l10n/app_localizations.dart';

/// Placeholder; replaced in a later task.
class ConversationScreen extends StatelessWidget {
  const ConversationScreen({super.key, required this.sessionId, this.start});
  final String sessionId;

  /// Opening turns passed by the router via `extra`.
  final SessionStart? start;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(AppLocalizations.of(context).sessionTitle)),
    );
  }
}
