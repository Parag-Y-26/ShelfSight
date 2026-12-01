import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import 'package:shelfsight/app.dart';
import 'package:shelfsight/core/app_controller.dart';
import 'package:shelfsight/core/strings.dart';
import 'package:shelfsight/core/theme.dart';
import 'package:shelfsight/screens/auth.dart';
import 'package:shelfsight/screens/dashboard.dart';
import 'package:shelfsight/screens/shelf_scan.dart';

import 'ai_provider_router_test.dart' show MemoryCredentials;
import 'runtime_settings_test.dart' show MemorySettings;
import 'standalone_controller_test.dart' show LocalTestCache;

class _FakeSandboxApi extends ApiClient {
  bool sandboxAvailable = true;
  bool _paired = false;
  final calls = <String>[];
  final multipartCalls = <Map<String, dynamic>>[];

  @override
  bool get paired => _paired;

  @override
  String? get serverAddress => 'https://sandbox.example';

  @override
  String get serverIdentity => 'https://sandbox.example';

  @override
  DateTime? get expiresAt =>
      DateTime.now().toUtc().add(const Duration(hours: 2));

  @override
  Future<Map<String, dynamic>> fetchPublicConfig() async {
    calls.add('GET /public-config');
    return {'cloud_mode': true, 'sandbox_mode': sandboxAvailable};
  }

  @override
  Future<Map<String, dynamic>> connectSandbox() async {
    calls.add('POST /sandbox-session');
    _paired = true;
    return {
      'owner': 'sandbox_deadbeef12345678',
      'session_token': 'sandbox-token',
      'expires_at': expiresAt!.toIso8601String(),
      'store_id': 'mall-store-1',
    };
  }

  @override
  Future<dynamic> get(String path, {Map<String, dynamic>? query}) async {
    calls.add('GET $path');
    if (path == '/config') {
      return jsonDecode(File('assets/defaults.json').readAsStringSync())
          as Map<String, dynamic>;
    }
    if (path == '/stores') {
      return {
        'items': [
          {
            'id': 'mall-store-1',
            'name': 'Apex Mart — Phoenix Mall, Pune',
            'currency': 'INR',
          },
        ],
      };
    }
    if (path == '/stores/mall-store-1/snapshot') {
      return {
        'store': {
          'id': 'mall-store-1',
          'name': 'Apex Mart — Phoenix Mall, Pune',
          'currency': 'INR',
          'unit': 'm',
        },
        'floors': [
          {'id': 'fl-1', 'name': 'Level 1 — FMCG & Beverages'},
        ],
        'shelves': [
          {
            'id': 'sh-1',
            'name': 'Aisle 1 - Bay A (Snacks)',
            'floor_id': 'fl-1',
          },
        ],
        'products': <dynamic>[],
        'items': <dynamic>[],
        'calibrations': <dynamic>[],
      };
    }
    return {};
  }

  @override
  Future<dynamic> postMultipart(
    String path, {
    Map<String, String> fields = const {},
    List<({String field, String filename, Uint8List bytes, String? mimeType})>
        files = const [],
  }) async {
    calls.add('POST_MULTIPART $path');
    multipartCalls.add({
      'path': path,
      'fields': fields,
      'files':
          files
              .map(
                (f) => {
                  'field': f.field,
                  'filename': f.filename,
                  'length': f.bytes.length,
                  'mimeType': f.mimeType,
                },
              )
              .toList(),
    });
    if (path.endsWith('/audit-diff')) {
      return {
        'items': [
          {
            'sku_name': "Lay's Magic Masala",
            'before_facings': 6,
            'after_facings': 0,
            'delta': -6,
            'status': 'out_of_shelf',
          },
          {
            'sku_name': 'Coca-Cola 600ml',
            'before_facings': 10,
            'after_facings': 7,
            'delta': -3,
            'status': 'misplaced',
          },
        ],
        'out_of_shelf_count': 1,
        'misplaced_count': 1,
        'restock_priority': ["Lay's Magic Masala"],
        'reasoning_summary':
            'Blue Lay’s gap detected on top shelf with 1 misplaced Coca-Cola.',
        'shelf_id': 'sh-1',
        'event_id': 'evt-audit-42',
        'source': 'gemini',
      };
    }
    if (path.endsWith('/copilot')) {
      return {
        'answer': 'Restock Bay A immediately.',
        'cited_event_ids': ['evt-visit-7'],
        'work_order_title': 'Shift A Restock Order',
        'tasks': [
          {
            'priority': 'P1_URGENT',
            'floor_name': 'Level 1 — FMCG & Beverages',
            'shelf_name': 'Aisle 1 - Bay A (Snacks)',
            'sku_name': "Lay's Magic Masala 52g",
            'current_qty': 2,
            'action': 'Restock 12 packs from backroom',
            'cited_event_ids': ['evt-visit-7'],
          },
        ],
        'shift_ticket_text':
            'SHIFT RESTOCK WORK ORDER: Shift A Restock Order\n1. [P1_URGENT] Lay\'s Magic Masala 52g',
      };
    }
    return {};
  }

  @override
  Future<dynamic> delete(String path) async {
    calls.add('DELETE $path');
    return null;
  }

  @override
  Future<void> revoke() async {
    calls.add('REVOKE /session');
    if (_paired) await delete('/session');
    _paired = false;
  }

  @override
  Future<void> clear({bool erase = true}) async {
    _paired = false;
  }
}

Future<AppController> _sandboxController(_FakeSandboxApi api) async {
  final config =
      jsonDecode(File('assets/defaults.json').readAsStringSync())
          as Map<String, dynamic>;
  return AppController.forTesting(
    api: api,
    config: config,
    cache: LocalTestCache(),
    settingsStore: MemorySettings(),
    aiCredentials: MemoryCredentials(),
    signedIn: false,
    supabaseConfigured: false,
    sandboxModeAvailable: true,
  );
}

Future<void> _pumpStrings(WidgetTester tester) async {
  for (var i = 0; i < 8; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 25)),
    );
    await tester.pump(const Duration(milliseconds: 50));
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('startPrivateSandbox and wipePrivateSandbox manage tenant lifecycle', () async {
    final api = _FakeSandboxApi();
    final app = await _sandboxController(api);
    await app.startPrivateSandbox();
    expect(app.authenticated, isTrue);
    expect(app.isSandbox, isTrue);
    expect(app.store?['name'], 'Apex Mart — Phoenix Mall, Pune');
    expect(api.calls, contains('POST /sandbox-session'));

    await app.wipePrivateSandbox();
    expect(app.authenticated, isFalse);
    expect(app.isSandbox, isFalse);
    expect(app.store, isNull);
    final deleteStores = api.calls.indexOf('DELETE /stores');
    final deleteSession = api.calls.indexOf('DELETE /session');
    expect(deleteStores, greaterThanOrEqualTo(0));
    expect(deleteSession, greaterThan(deleteStores));
  });

  testWidgets('AuthScreen launches sandbox and collapses non-Gemini providers', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(480, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    debugDefaultTargetPlatformOverride = TargetPlatform.linux;
    addTearDown(() => debugDefaultTargetPlatformOverride = null);

    final api = _FakeSandboxApi();
    final app = await _sandboxController(api);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [appControllerProvider.overrideWith((ref) => app)],
        child: const ShelfSightApp(),
      ),
    );
    await _pumpStrings(tester);
    await tester.pumpAndSettle();

    expect(find.text('Launch Private Owner Sandbox'), findsWidgets);
    expect(
      find.text(
        'Creates an isolated ephemeral tenant for your session. Zero shared data.',
      ),
      findsOneWidget,
    );

    final authScrollable = find.byType(Scrollable).first;
    final geminiTile = find.byKey(const ValueKey('ai-provider-gemini'));
    await tester.dragUntilVisible(
      geminiTile,
      authScrollable,
      const Offset(0, -300),
    );
    await tester.pumpAndSettle();
    expect(geminiTile, findsOneWidget);
    expect(
      find.descendant(of: geminiTile, matching: find.text('Gemini')),
      findsOneWidget,
    );

    final expander = find.byKey(const ValueKey('advanced-providers-expander'));
    await tester.dragUntilVisible(
      expander,
      authScrollable,
      const Offset(0, -250),
    );
    await tester.pumpAndSettle();
    expect(expander, findsOneWidget);
    // NIM & OpenRouter are collapsed under the expander initially.
    expect(find.text('NVIDIA NIM'), findsNothing);
    expect(find.text('OpenRouter'), findsNothing);

    await tester.ensureVisible(expander);
    await tester.tap(expander);
    await tester.pumpAndSettle();
    expect(find.text('NVIDIA NIM'), findsOneWidget);
    expect(find.text('OpenRouter'), findsOneWidget);

    final launch = find.byKey(const ValueKey('launch-sandbox-button'));
    await tester.dragUntilVisible(
      launch,
      authScrollable,
      const Offset(0, 300),
    );
    await tester.ensureVisible(launch);
    await tester.tap(launch);
    await _pumpStrings(tester);
    await tester.pumpAndSettle();

    expect(find.byType(DashboardScreen), findsOneWidget);
    expect(find.text('Apex Mart — Phoenix Mall, Pune'), findsWidgets);
    expect(
      find.text('Private Tenant Isolated · Zero Biometrics · Ephemeral Session'),
      findsOneWidget,
    );
    debugDefaultTargetPlatformOverride = null;
  });

  testWidgets('DashboardScreen Co-Pilot queries API, copies work order, and wipes data', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(480, 1100);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    debugDefaultTargetPlatformOverride = TargetPlatform.linux;
    addTearDown(() => debugDefaultTargetPlatformOverride = null);

    String? clipboardText;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(SystemChannels.platform, (call) async {
          if (call.method == 'Clipboard.setData') {
            clipboardText = (call.arguments as Map)['text']?.toString();
          }
          return null;
        });
    addTearDown(
      () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(SystemChannels.platform, null),
    );

    final semantics = tester.ensureSemantics();
    final api = _FakeSandboxApi();
    final app = await _sandboxController(api);
    await app.startPrivateSandbox();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [appControllerProvider.overrideWith((ref) => app)],
        child: const ShelfSightApp(),
      ),
    );
    await _pumpStrings(tester);
    await tester.pumpAndSettle();

    final dashScrollable = find.byType(Scrollable).first;
    final copilotCard = find.byKey(const ValueKey('floor-ops-copilot-card'));
    await tester.dragUntilVisible(
      copilotCard,
      dashScrollable,
      const Offset(0, -300),
    );
    await tester.pumpAndSettle();

    expect(find.text('Floor Ops AI Co-Pilot'), findsOneWidget);
    await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));

    // Empty submission should not call /copilot.
    final askButton = find.byKey(const ValueKey('copilot-ask-button'));
    await tester.ensureVisible(askButton);
    await tester.tap(askButton);
    await tester.pumpAndSettle();
    expect(api.multipartCalls, isEmpty);

    final hiChip = find.text('हिं');
    await tester.drag(dashScrollable, const Offset(0, 300));
    await tester.pumpAndSettle();
    await tester.ensureVisible(hiChip);
    await tester.pumpAndSettle();
    await tester.tap(hiChip);
    await tester.pumpAndSettle();

    // Unsupported native microphone falls back cleanly without crashing.
    final voiceButton = find.byKey(const ValueKey('copilot-voice-button'));
    await tester.ensureVisible(voiceButton);
    await tester.pumpAndSettle();
    await tester.tap(voiceButton);
    await tester.pumpAndSettle();
    expect(
      find.text('Browser microphone is unavailable. Type your question instead.'),
      findsOneWidget,
    );

    final quickChip = find.text('Generate P1 shift restock work order');
    await tester.drag(dashScrollable, const Offset(0, 300));
    await tester.pumpAndSettle();
    await tester.ensureVisible(quickChip);
    await tester.pumpAndSettle();
    await tester.tap(quickChip);
    await _pumpStrings(tester);
    await tester.pumpAndSettle();

    final copilotCall = api.multipartCalls.last;
    expect(copilotCall['path'], '/stores/mall-store-1/copilot');
    expect(copilotCall['fields'], {
      'language': 'hi',
      'question': 'Generate P1 shift restock work order',
    });
    expect(find.text('Shift A Restock Order'), findsOneWidget);
    expect(find.text('P1_URGENT'), findsOneWidget);
    expect(find.text('evt-visit-7'), findsOneWidget);

    final copyBtn = find.byKey(const ValueKey('copy-shift-work-order'));
    await tester.dragUntilVisible(
      copyBtn,
      dashScrollable,
      const Offset(0, -250),
    );
    await tester.ensureVisible(copyBtn);
    await tester.tap(copyBtn);
    await tester.pumpAndSettle();
    expect(clipboardText, contains('Shift A Restock Order'));

    final wipeBtn = find.byKey(const ValueKey('wipe-my-data-button'));
    await tester.dragUntilVisible(
      wipeBtn,
      dashScrollable,
      const Offset(0, 300),
    );
    await tester.ensureVisible(wipeBtn);
    await tester.tap(wipeBtn);
    await _pumpStrings(tester);
    await tester.pumpAndSettle();
    expect(find.byType(AuthScreen), findsOneWidget);
    expect(api.calls, contains('DELETE /stores'));
    expect(api.calls, contains('DELETE /session'));
    await tester.pumpWidget(const SizedBox.shrink());
    semantics.dispose();
    debugDefaultTargetPlatformOverride = null;
  });

  testWidgets('ShelfScanScreen Planogram Diff Audit loads sample mall bay photos', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(560, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
          const MethodChannel('plugins.flutter.io/camera'),
          (call) async =>
              call.method == 'availableCameras' ? <Map<String, Object>>[] : null,
        );
    addTearDown(
      () => TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(
            const MethodChannel('plugins.flutter.io/camera'),
            null,
          ),
    );

    final api = _FakeSandboxApi();
    final app = await _sandboxController(api);
    await app.startPrivateSandbox();

    final router = GoRouter(
      routes: [
        GoRoute(
          path: '/',
          builder: (_, _) => const ShelfScanScreen(shelfId: 'sh-1'),
        ),
      ],
    );
    addTearDown(router.dispose);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [appControllerProvider.overrideWith((ref) => app)],
        child: MaterialApp.router(
          theme: buildTheme(),
          supportedLocales: const [Locale('en')],
          localizationsDelegates: const [
            AppStrings.delegate,
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          routerConfig: router,
        ),
      ),
    );
    await _pumpStrings(tester);
    await tester.pumpAndSettle();

    expect(find.text('Single Bay Scan'), findsOneWidget);
    expect(find.text('Planogram Diff Audit'), findsOneWidget);
    await tester.tap(find.text('Planogram Diff Audit'));
    await tester.pumpAndSettle();

    final loadSample = find.byKey(const ValueKey('load-sample-bay-photos'));
    await tester.ensureVisible(loadSample);
    await tester.tap(loadSample);
    await _pumpStrings(tester);
    await tester.pumpAndSettle();

    final diffCall = api.multipartCalls.last;
    expect(diffCall['path'], '/stores/mall-store-1/shelves/sh-1/audit-diff');
    final uploadedFiles = diffCall['files'] as List;
    expect(uploadedFiles.map((f) => f['field']), ['before', 'after']);
    expect((uploadedFiles[0]['length'] as int), greaterThan(10000));
    expect((uploadedFiles[1]['length'] as int), greaterThan(10000));

    final resultsCard = find.byKey(const ValueKey('planogram-audit-results'));
    await tester.dragUntilVisible(
      resultsCard,
      find.byType(Scrollable).first,
      const Offset(0, -250),
    );
    await tester.pumpAndSettle();

    expect(find.text('Out-of-Shelf: 1'), findsOneWidget);
    expect(find.text('Misplaced: 1'), findsOneWidget);
    expect(find.text("Lay's Magic Masala"), findsOneWidget);
    expect(find.text('Before 6 → After 0 (Δ -6)'), findsOneWidget);
    expect(
      find.text(
        'Blue Lay’s gap detected on top shelf with 1 misplaced Coca-Cola.',
      ),
      findsOneWidget,
    );
  });
}
