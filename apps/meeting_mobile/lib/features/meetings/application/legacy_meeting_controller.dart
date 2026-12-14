import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:meeting_mobile/core/types/legacy_document.dart';
import 'package:meeting_mobile/core/errors/meeting_request_error.dart';
import 'package:meeting_mobile/core/network/box_api_client.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/audio/pcm_frame_buffer.dart';

class MeetingController extends ChangeNotifier {
  MeetingController({
    Recorder? recorder,
    this.autoDiscovery = true,
    this.requireAccount = false,
  }) : recorder = recorder ?? Recorder();
  final Recorder recorder;
  final _frames = PcmFrameBuffer();
  final bool autoDiscovery;
  final bool requireAccount;
  String account = '', token = '';
  bool groupsAvailable = false, newAccount = false;
  bool groupAudioWs = false;
  String displayName = '';
  bool muted = false;
  Doc? box;
  bool discovering = false, disposed = false;
  String base = '', error = '', message = '正在自动寻找会议盒子';
  bool connected = false,
      busy = false,
      recording = false,
      ending = false,
      pumping = false;
  Doc? current;
  List<Doc> history = [];
  Directory? spool;
  int nextSeq = 0, pending = 0;
  double level = 0;
  Timer? timer;
  StreamSubscription<Uint8List>? subscription;
  Future<void> writes = Future.value();
  Future<void>? pumpTask;
  Future<void>? endTask;
  bool polling = false;
  bool uploadReachable = true;
  bool get networkAvailable => connected && uploadReachable;
  bool get locked => busy || recording || ending || pending > 0;
  List<dynamic> get segments => current?['segments'] ?? [];
  String get id => current!['id'];

  Future<void> init() async {
    final config = await recorder.settings();
    base = config['base'] ?? '';
    if (requireAccount) {
      account = config['account'] ?? '';
      token = config['sessionToken'] ?? '';
    }
    spool = Directory('${config['files']}/pending');
    await spool!.create(recursive: true);
    if (await File('${spool!.path}/session.json').exists()) {
      final saved = jsonDecode(
        await File('${spool!.path}/session.json').readAsString(),
      );
      current = saved['meeting'];
      if (base != saved['base']) {
        account = '';
        token = '';
      }
      base = saved['base'];
      ending = true;
      pending = (await chunks()).length;
      message = '发现未完成会议，请连接原盒子后重试结束';
    }
    timer = Timer.periodic(const Duration(seconds: 3), (_) => poll());
    notifyListeners();
    if (autoDiscovery) unawaited(autoConnect());
  }

  Future<void> autoConnect() async {
    if (disposed || connected || discovering || busy || recording || pumping) {
      return;
    }
    discovering = true;
    try {
      final candidates = <String>{};
      var nearby = <String>[];
      try {
        nearby = await recorder.discover();
      } catch (_) {
        /* Retry on next poll. */
      }
      if (ending) {
        candidates.add(base);
      } else {
        if (base.isNotEmpty) candidates.add(base);
        candidates.addAll(nearby);
        candidates.add(
          'http://192.168.50.1:8091',
        ); // Configured meeting hotspot, not a historical LAN IP.
      }
      for (final address in candidates) {
        if (disposed || busy || connected) return;
        await connect(address, automatic: true);
        if (connected) return;
      }
      message = '请连接盒子的 Wi-Fi，App 会自动连接';
      notifyListeners();
    } finally {
      discovering = false;
    }
  }

  Future<void> connect(String address, {bool automatic = false}) async {
    if (recording || pumping) return;
    busy = true;
    error = '';
    notifyListeners();
    try {
      final normalized = address.trim().replaceAll(RegExp(r'/+$'), '');
      final uri = Uri.parse(
        normalized.contains('://') ? normalized : 'http://$normalized',
      );
      if (!['http', 'https'].contains(uri.scheme) ||
          uri.host.isEmpty ||
          (uri.path.isNotEmpty && uri.path != '/') ||
          uri.hasQuery ||
          uri.userInfo.isNotEmpty) {
        throw Exception('请输入盒子地址，例如 http://192.168.50.1:8091');
      }
      if (ending && uri.toString() != base) {
        throw Exception('存在未完成上传，请先连接原盒子完成会议。');
      }
      final api = MeetingApi(
        uri.toString(),
        timeout: const Duration(seconds: 3),
      );
      final health = await api.call('/health');
      if (health['service'] != 'rk3588-meeting' ||
          health['status'] != 'ready') {
        throw Exception('此地址不是已就绪的会议盒子。');
      }
      if (requireAccount && health['auth_required'] != true) {
        throw Exception('请先升级盒子的会议服务。');
      }
      if (!ending && base != uri.toString()) {
        current = null;
        history = [];
        box = null;
        if (token.isNotEmpty) await clearAccount();
      }
      base = uri.toString();
      await recorder.save(base);
      connected = true;
      groupsAvailable = health['groups'] == true;
      groupAudioWs = health['group_audio_ws'] == true;
      uploadReachable = true;
      message = '盒子已连接 · 本地处理';
      if (requireAccount) {
        if (token.isEmpty) return;
        try {
          final info = await this.api.call('/api/account');
          account = info['account'];
          displayName = info['name'] ?? account;
        } on MeetingRequestError catch (e) {
          if (e.status != 401) rethrow;
          await clearAccount();
          return;
        }
      }
      await refresh();
      if (ending) await end();
    } catch (e) {
      connected = false;
      if (!automatic) fail(e);
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  MeetingApi get api => MeetingApi(base, token: token);

  Future<void> login(
    String name,
    String password, {
    String display = '',
  }) async {
    if (!connected || busy) return;
    busy = true;
    error = '';
    notifyListeners();
    try {
      final result = await MeetingApi(base).call(
        '/api/account',
        json: {
          'account': name,
          'password': password,
          if (display.isNotEmpty) 'name': display,
        },
      );
      final session = File('${spool!.path}/session.json');
      if (ending && await session.exists()) {
        final saved = jsonDecode(await session.readAsString());
        if (saved['account'] != result['account']) {
          await MeetingApi(
            base,
            token: result['token'],
          ).call('/api/logout', json: {});
          throw Exception('请使用创建未完成会议的账号登录。');
        }
      }
      await recorder.saveAccount(result['account'], result['token']);
      account = result['account'];
      displayName = result['name'] ?? account;
      newAccount = result['created'] == true;
      token = result['token'];
      await refresh();
      if (ending) await end();
    } catch (e) {
      fail(e);
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> clearAccount() async {
    account = '';
    displayName = '';
    newAccount = false;
    token = '';
    history = [];
    box = null;
    await recorder.saveAccount('', '');
  }

  Future<void> logout() async {
    if (locked) return;
    busy = true;
    notifyListeners();
    try {
      await api.call('/api/logout', json: {});
      await clearAccount();
      current = null;
      error = '';
    } catch (e) {
      fail(e);
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> loadBox() async {
    try {
      box = Map<String, dynamic>.from(await api.call('/api/box'));
      notifyListeners();
    } catch (e) {
      fail(e);
    }
  }

  Future<void> toggleMic() async {
    try {
      final next = !muted;
      await recorder.mute(next);
      muted = next;
      if (muted) level = 0;
      notifyListeners();
    } catch (e) {
      fail(e);
    }
  }

  void fail(Object e) {
    error = e.toString().replaceFirst('Exception: ', '');
    notifyListeners();
  }

  Future<void> refresh() async {
    history = List<Doc>.from(
      (await api.call('/api/meetings') as List).map(
        (e) => Map<String, dynamic>.from(e),
      ),
    );
    notifyListeners();
  }

  Future<void> select(Doc doc) async {
    if (locked) return;
    current = Map<String, dynamic>.from(
      await api.call('/api/meetings/${doc['id']}'),
    );
    error = '';
    notifyListeners();
  }

  Future<void> saveSession() async {
    final f = File('${spool!.path}/session.tmp');
    await f.writeAsString(
      jsonEncode({'meeting': current, 'base': base, 'account': account}),
      flush: true,
    );
    await f.rename('${spool!.path}/session.json');
  }

  Future<List<File>> chunks() async {
    final files = await spool!
        .list()
        .where((e) => e.path.endsWith('.pcm'))
        .cast<File>()
        .toList();
    files.sort((a, b) => a.path.compareTo(b.path));
    return files;
  }

  Future<void> start(String title) async {
    if (!connected || locked) return;
    busy = true;
    error = '';
    notifyListeners();
    var created = false;
    try {
      current = Map<String, dynamic>.from(
        await api.call(
          '/api/meetings',
          json: {
            'title': title,
            'client_created': DateTime.now().millisecondsSinceEpoch / 1000,
          },
        ),
      );
      created = true;
      nextSeq = current!['next_seq'];
      ending = false;
      await saveSession();
      _frames.flush();
      subscription = recorder.audio.listen(
        (data) {
          for (final frame in _frames.add(data)) {
            writes = writes.then((_) => enqueue(frame)).catchError((
              Object e,
            ) async {
              fail(e);
              unawaited(Future<void>(() => end()));
            });
          }
        },
        onError: (Object e) {
          fail(e);
          unawaited(end());
        },
      );
      recording = true;
      muted = false;
      await recorder.start();
      message = '正在收音 · 文字按语音停顿返回';
    } catch (e) {
      fail(e);
      recording = false;
      await recorder.stop();
      await subscription?.cancel();
      if (created) {
        ending = true;
      }
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<void> enqueue(Uint8List pcm) async {
    if (pcm.isEmpty) return;
    final seq = nextSeq++;
    final path = '${spool!.path}/${seq.toString().padLeft(9, '0')}.pcm';
    final temporary = File('$path.part');
    await temporary.writeAsBytes(pcm, flush: true);
    await temporary.rename(path);
    pending++;
    var amplitude = 0;
    final count = pcm.length < 2048 ? pcm.length : 2048;
    for (var i = 0; i + 1 < count; i += 2) {
      var sample = pcm[i] | (pcm[i + 1] << 8);
      if (sample >= 32768) sample -= 65536;
      amplitude += sample.abs();
    }
    level = count < 2 ? 0 : (amplitude * 12 / (count * 32768)).clamp(0.0, 1.0);
    notifyListeners();
    unawaited(pump());
    if (pending >= 120 && recording) {
      fail('网络中断或处理速度不足，已停止采音。待传片段保存在本机，请恢复连接后重试结束。');
      // Do not await end here: it waits for the write chain containing this call.
      unawaited(Future<void>(() => end()));
    }
  }

  Future<void> pump() {
    if (pumpTask != null) return pumpTask!;
    pumpTask = drain().whenComplete(() {
      pumpTask = null;
    });
    return pumpTask!;
  }

  Future<void> drain() async {
    pumping = true;
    try {
      while (true) {
        final queue = await chunks();
        if (queue.isEmpty) break;
        final f = queue.first;
        final seq = int.parse(f.uri.pathSegments.last.split('.').first);
        current = Map<String, dynamic>.from(
          await api.call(
            '/api/meetings/$id/chunk',
            pcm: await f.readAsBytes(),
            seq: seq,
          ),
        );
        uploadReachable = true;
        await f.delete();
        pending = (await chunks()).length;
        notifyListeners();
      }
    } catch (e) {
      if (e is SocketException || e is TimeoutException || e is HttpException) {
        uploadReachable = false;
      }
      fail(e);
    } finally {
      pumping = false;
      notifyListeners();
    }
  }

  Future<void> end() {
    if (endTask != null) return endTask!;
    endTask = finishMeeting().whenComplete(() {
      endTask = null;
      notifyListeners();
    });
    return endTask!;
  }

  Future<void> finishMeeting() async {
    if (recording) {
      recording = false;
      ending = true;
      message = '正在保存末尾转写';
      notifyListeners();
      await recorder.stop();
      await Future<void>.delayed(const Duration(milliseconds: 100));
      await subscription?.cancel();
      subscription = null;
      final tail = _frames.flush();
      if (tail.isNotEmpty) writes = writes.then((_) => enqueue(tail));
    }
    if (current == null) return;
    ending = true;
    error = '';
    notifyListeners();
    try {
      await writes;
      await pump();
      pending = (await chunks()).length;
      if (pending > 0) {
        throw Exception('还有 $pending 个片段未上传，已保存在手机，请恢复连接后重试结束。');
      }
      current = Map<String, dynamic>.from(
        await api.call('/api/meetings/$id/finish', json: {}),
      );
      await summarize();
      final session = File('${spool!.path}/session.json');
      if (await session.exists()) await session.delete();
      ending = false;
      level = 0;
      await refresh();
    } catch (e) {
      fail(e);
    }
    notifyListeners();
  }

  Future<void> summarize() async {
    if (segments.isEmpty) {
      message = '会议已结束，没有识别到可总结的语音';
      return;
    }
    current = Map<String, dynamic>.from(await api.call('/api/meetings/$id'));
    if (current!['summary_state'] != 'running' &&
        current!['summary_state'] != 'done') {
      current = Map<String, dynamic>.from(
        await api.call('/api/meetings/$id/summary', json: {}),
      );
    }
    message = current!['summary_state'] == 'done'
        ? '会议总结已完成'
        : '盒子正在总结，可稍后在历史中查看';
    notifyListeners();
  }

  // Called only after the user explicitly confirms loss of unsent local audio.
  Future<void> discardPendingAndFinish() async {
    if (recording || pumping || endTask != null) return;
    try {
      // Verify the original box is reachable before clearing any local audio.
      current = Map<String, dynamic>.from(await api.call('/api/meetings/$id'));
      for (final file in await chunks()) {
        await file.delete();
      }
      pending = 0;
      await end();
    } catch (e) {
      fail(e);
    }
  }

  Future<void> poll() async {
    if (disposed || polling || busy) return;
    if (!connected) {
      if (autoDiscovery) await autoConnect();
      return;
    }
    polling = true;
    try {
      if (pending > 0 && !ending) await pump();
      if (current?['summary_state'] == 'running' &&
          !recording &&
          (!requireAccount || token.isNotEmpty)) {
        current = Map<String, dynamic>.from(
          await api.call('/api/meetings/$id'),
        );
        if (current!['summary_state'] == 'done') {
          message = '会议总结已完成';
          await refresh();
        }
        if (current!['summary_state'] == 'error') fail(current!['error']);
        notifyListeners();
      } else if (!recording && !ending) {
        await MeetingApi(
          base,
          timeout: const Duration(seconds: 3),
        ).call('/health');
      }
    } catch (e) {
      if (!recording && !ending) {
        connected = false;
        message = '连接已断开，正在自动重连盒子';
        notifyListeners();
      } else {
        fail(e);
      }
    } finally {
      polling = false;
    }
  }

  @override
  void dispose() {
    disposed = true;
    timer?.cancel();
    subscription?.cancel();
    super.dispose();
  }

  @override
  void notifyListeners() {
    if (!disposed) super.notifyListeners();
  }
}
