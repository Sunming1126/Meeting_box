import 'package:flutter/foundation.dart';
import 'dart:convert';
import 'package:crypto/crypto.dart';
import '../audio/native_audio_bridge.dart';
import '../storage/preferences_store.dart';
import 'box_api_client.dart';

class BoxEndpoint {
  const BoxEndpoint({
    required this.base,
    required this.boxId,
    required this.account,
    required this.token,
  });
  final String base, boxId, account, token;
  String get scope => '$boxId|$account';
  MeetingApi get api => MeetingApi(base, token: token);
}

/// Discovery and authentication do not gate local recording or local history.
class BoxConnection extends ChangeNotifier {
  BoxConnection(this.recorder, this.preferences);
  final Recorder recorder;
  final PreferencesStore preferences;
  String base = '',
      boxId = '',
      account = '',
      token = '',
      message = '未连接盒子，仍可本地记录';
  bool connected = false,
      authenticated = false,
      refreshing = false,
      disposed = false;
  BoxEndpoint? get endpoint =>
      connected && authenticated && boxId.isNotEmpty && account.isNotEmpty
      ? BoxEndpoint(base: base, boxId: boxId, account: account, token: token)
      : null;
  String? get localOwnerScope =>
      boxId.isNotEmpty && account.isNotEmpty && token.isNotEmpty
      ? '$boxId|$account'
      : null;

  Future<void> refresh() async {
    if (refreshing || disposed) return;
    refreshing = true;
    try {
      final settings = await recorder.settings();
      account = settings['account'] as String? ?? '';
      token = settings['sessionToken'] as String? ?? '';
      base = (settings['base'] as String? ?? '').replaceFirst(
        RegExp(r'/$'),
        '',
      );
      boxId = await preferences.get('box.identity:$base') ?? '';
      final configuredBase = base;
      final tokenKey = token.isEmpty
          ? null
          : 'auth.box:${sha256.convert(utf8.encode(token))}';
      final credentialBox = tokenKey == null
          ? null
          : await preferences.get(tokenKey);
      final candidates = <String>[if (base.isNotEmpty) base];
      var discovered = false;
      var index = 0;
      connected = false;
      authenticated = false;
      while (index < candidates.length || !discovered) {
        if (index >= candidates.length) {
          discovered = true;
          try {
            for (final address in await recorder.discover()) {
              if (!candidates.contains(address)) candidates.add(address);
            }
          } catch (_) {}
          if (index >= candidates.length) break;
        }
        final address = candidates[index++];
        try {
          final public = MeetingApi(
            address,
            timeout: const Duration(seconds: 3),
          );
          final capabilities = await public.call('/api/capabilities') as Map;
          if (capabilities['phone_transcript_v2'] != true ||
              capabilities['boxId'] is! String) {
            continue;
          }
          if (credentialBox != null && credentialBox != capabilities['boxId']) {
            continue;
          }
          if (token.isNotEmpty &&
              credentialBox == null &&
              address != configuredBase) {
            continue;
          }
          base = address;
          boxId = capabilities['boxId'] as String;
          connected = true;
          await preferences.set('box.identity:$base', boxId);
          await recorder.save(base);
          if (token.isNotEmpty &&
              (credentialBox == boxId || address == configuredBase)) {
            try {
              final info =
                  await MeetingApi(
                        base,
                        token: token,
                        timeout: const Duration(seconds: 3),
                      ).call('/api/account')
                      as Map;
              if (info['account'] == account) {
                authenticated = true;
                if (tokenKey != null) await preferences.set(tokenKey, boxId);
              }
            } catch (_) {
              /* Local records remain available when a session expires. */
            }
          }
          message = authenticated ? '盒子已连接 · 文字可同步' : '盒子已连接 · 登录原账号后可同步总结';
          break;
        } catch (_) {
          /* Keep the previous identity scoped to its saved address. */
        }
      }
      if (!connected) message = '未连接盒子，会议保存在本机';
    } catch (e) {
      message = '盒子连接暂不可用，仍可本地记录';
    } finally {
      refreshing = false;
      if (!disposed) notifyListeners();
    }
  }

  @override
  void dispose() {
    disposed = true;
    super.dispose();
  }
}
