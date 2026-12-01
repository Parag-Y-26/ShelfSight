import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/app_controller.dart';
import '../core/copilot_voice.dart';
import '../core/strings.dart';
import '../core/theme.dart';
import 'event_citation.dart';
import 'shared.dart';

class FloorOpsCopilotCard extends ConsumerStatefulWidget {
  const FloorOpsCopilotCard({super.key});

  @override
  ConsumerState<FloorOpsCopilotCard> createState() =>
      _FloorOpsCopilotCardState();
}

class _FloorOpsCopilotCardState extends ConsumerState<FloorOpsCopilotCard> {
  final _question = TextEditingController();
  final _voice = CopilotVoiceRecorder();
  String _language = 'en';
  bool _busy = false;
  bool _recording = false;
  String? _errorKey;
  String? _storeId;
  Map<String, dynamic>? _response;

  @override
  void dispose() {
    _question.dispose();
    _voice.dispose();
    super.dispose();
  }

  Future<void> _submit({
    String? questionOverride,
    Uint8List? audioBytes,
    String audioMime = 'audio/webm',
  }) async {
    final app = ref.read(appControllerProvider);
    final storeId = app.store?['id']?.toString();
    final generation = app.identityGeneration;
    final text = (questionOverride ?? _question.text).trim();
    if (_busy || storeId == null || (text.isEmpty && audioBytes == null)) {
      return;
    }
    if (questionOverride != null) _question.text = questionOverride;
    setState(() {
      _busy = true;
      _errorKey = null;
    });
    try {
      final result = await app.repository.postMultipart(
        '/stores/${Uri.encodeComponent(storeId)}/copilot',
        fields: {
          'language': _language,
          if (text.isNotEmpty) 'question': text,
        },
        files: [
          if (audioBytes != null)
            (
              field: 'audio',
              filename: 'shift_query.webm',
              bytes: audioBytes,
              mimeType: audioMime,
            ),
        ],
      );
      if (!mounted ||
          app.identityGeneration != generation ||
          app.store?['id']?.toString() != storeId) {
        return;
      }
      setState(() => _response = Map<String, dynamic>.from(result as Map));
    } catch (error) {
      if (mounted) setState(() => _errorKey = friendlyError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _toggleVoice() async {
    if (_busy) return;
    if (_recording) {
      setState(() => _recording = false);
      try {
        final recorded = await _voice.stop();
        if (recorded != null && recorded.bytes.isNotEmpty && mounted) {
          await _submit(
            audioBytes: recorded.bytes,
            audioMime: recorded.mimeType,
          );
        }
      } catch (_) {
        if (mounted) setState(() => _errorKey = 'copilotVoiceUnavailable');
      }
      return;
    }
    if (!_voice.supported) {
      setState(() => _errorKey = 'copilotVoiceUnavailable');
      return;
    }
    try {
      await _voice.start();
      if (mounted) {
        setState(() {
          _recording = true;
          _errorKey = null;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _errorKey = 'copilotVoiceUnavailable');
    }
  }

  Future<void> _copyTicket(String ticket) async {
    await Clipboard.setData(ClipboardData(text: ticket));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(tr(context, 'copilotWorkOrderCopied'))),
    );
  }

  Color _priorityColor(String priority) => switch (priority) {
    'P1_URGENT' => Tokens.danger,
    'P2_HIGH' => Tokens.warning,
    _ => Tokens.teal,
  };

  @override
  Widget build(BuildContext context) {
    final app = ref.watch(appControllerProvider);
    final currentStoreId = app.store?['id']?.toString();
    if (_storeId != currentStoreId) {
      _storeId = currentStoreId;
      _response = null;
      _errorKey = null;
    }
    if (currentStoreId == null) return const SizedBox.shrink();

    final theme = Theme.of(context);
    final response = _response;
    final tasks =
        (response?['tasks'] as List? ?? const [])
            .whereType<Map>()
            .map((e) => Map<String, dynamic>.from(e))
            .toList();
    final citedEvents =
        (response?['cited_event_ids'] as List? ?? const [])
            .map((e) => e.toString())
            .where((e) => e.isNotEmpty)
            .toList();
    final ticketText = response?['shift_ticket_text']?.toString() ?? '';

    return InfoCard(
      key: const ValueKey('floor-ops-copilot-card'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.support_agent, color: Tokens.teal),
              const SizedBox(width: Tokens.sm),
              Expanded(
                child: Text(
                  tr(context, 'copilotTitle'),
                  style: theme.textTheme.titleLarge?.copyWith(
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: Tokens.xs),
          Text(
            tr(context, 'copilotSubtitle'),
            style: theme.textTheme.bodySmall?.copyWith(color: Tokens.muted),
          ),
          const SizedBox(height: Tokens.md),
          SegmentedButton<String>(
            key: const ValueKey('copilot-language-selector'),
            segments: [
              ButtonSegment<String>(
                value: 'en',
                label: Text(tr(context, 'copilotLangEn')),
              ),
              ButtonSegment<String>(
                value: 'hi',
                label: Text(tr(context, 'copilotLangHi')),
              ),
              ButtonSegment<String>(
                value: 'mr',
                label: Text(tr(context, 'copilotLangMr')),
              ),
            ],
            selected: {_language},
            onSelectionChanged:
                _busy
                    ? null
                    : (selected) {
                      if (selected.isNotEmpty) {
                        setState(() => _language = selected.first);
                      }
                    },
          ),
          const SizedBox(height: Tokens.md),
          Wrap(
            spacing: Tokens.sm,
            runSpacing: Tokens.sm,
            children: [
              ActionChip(
                label: Text(tr(context, 'copilotChipP1')),
                onPressed:
                    _busy
                        ? null
                        : () => _submit(
                          questionOverride: tr(context, 'copilotChipP1'),
                        ),
              ),
              ActionChip(
                label: Text(tr(context, 'copilotChipLowDwell')),
                onPressed:
                    _busy
                        ? null
                        : () => _submit(
                          questionOverride: tr(context, 'copilotChipLowDwell'),
                        ),
              ),
            ],
          ),
          const SizedBox(height: Tokens.md),
          TextField(
            key: const ValueKey('copilot-question-field'),
            controller: _question,
            enabled: !_busy,
            minLines: 1,
            maxLines: 3,
            decoration: InputDecoration(
              labelText: tr(context, 'copilotPromptHint'),
            ),
            onSubmitted: (_) => _submit(),
          ),
          const SizedBox(height: Tokens.sm),
          Wrap(
            spacing: Tokens.sm,
            runSpacing: Tokens.sm,
            children: [
              BrandButton(
                key: const ValueKey('copilot-ask-button'),
                label: tr(context, _busy ? 'rsPleaseWait' : 'copilotSend'),
                icon: Icons.send_outlined,
                onPressed: _busy ? null : () => _submit(),
              ),
              OutlinedButton.icon(
                key: const ValueKey('copilot-voice-button'),
                onPressed: _busy ? null : _toggleVoice,
                icon: Icon(
                  _recording ? Icons.stop_circle_outlined : Icons.mic_none,
                  color: _recording ? Tokens.danger : Tokens.teal,
                ),
                label: Text(
                  tr(
                    context,
                    _recording ? 'copilotVoiceStop' : 'copilotVoiceStart',
                  ),
                ),
              ),
            ],
          ),
          if (_busy) ...[
            const SizedBox(height: Tokens.sm),
            const LinearProgressIndicator(),
          ],
          if (_errorKey != null) ...[
            const SizedBox(height: Tokens.sm),
            ErrorNotice(message: tr(context, _errorKey!)),
          ],
          if (response != null) ...[
            const Divider(height: Tokens.lg),
            Text(
              response['work_order_title']?.toString() ?? '',
              style: theme.textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: Tokens.xs),
            Text(response['answer']?.toString() ?? ''),
            const SizedBox(height: Tokens.sm),
            if (tasks.isEmpty)
              Text(
                tr(context, 'copilotNoTasks'),
                style: theme.textTheme.bodySmall?.copyWith(color: Tokens.muted),
              )
            else
              for (final task in tasks)
                Padding(
                  padding: const EdgeInsets.only(bottom: Tokens.sm),
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      color: Tokens.pale,
                      borderRadius: BorderRadius.circular(Tokens.md),
                      border: Border.all(
                        color: Tokens.line.withValues(alpha: 0.35),
                      ),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.all(Tokens.sm),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Wrap(
                            spacing: Tokens.sm,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            children: [
                              Text(
                                task['priority']?.toString() ?? '',
                                style: theme.textTheme.labelMedium?.copyWith(
                                  color: _priorityColor(
                                    task['priority']?.toString() ?? '',
                                  ),
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                              Text(
                                '${task['floor_name']} · ${task['shelf_name']}',
                                style: theme.textTheme.bodySmall?.copyWith(
                                  color: Tokens.muted,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: Tokens.xs),
                          Text(
                            '${task['sku_name']}${task['current_qty'] == null ? '' : ' (Qty: ${task['current_qty']})'}',
                            style: theme.textTheme.titleSmall?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          Text(task['action']?.toString() ?? ''),
                        ],
                      ),
                    ),
                  ),
                ),
            if (citedEvents.isNotEmpty) ...[
              const SizedBox(height: Tokens.xs),
              Text(
                tr(context, 'copilotCitedEvents'),
                style: theme.textTheme.labelMedium?.copyWith(
                  color: Tokens.muted,
                ),
              ),
              Wrap(
                spacing: Tokens.xs,
                children: [
                  for (final eventId in citedEvents)
                    EventCitation(eventId: eventId),
                ],
              ),
            ],
            if (ticketText.isNotEmpty) ...[
              const SizedBox(height: Tokens.sm),
              BrandButton(
                key: const ValueKey('copy-shift-work-order'),
                label: tr(context, 'copilotCopyWorkOrder'),
                icon: Icons.copy_all_outlined,
                outlined: true,
                onPressed: () => _copyTicket(ticketText),
              ),
            ],
          ],
        ],
      ),
    );
  }
}
