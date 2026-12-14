import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/meeting.dart';

class FakeRecorder extends Recorder {
  FakeRecorder(this.path, {this.endpoints = const []});
  final String path;
  final List<String> endpoints;
  final stream = StreamController<Uint8List>.broadcast();
  @override
  Stream<Uint8List> get audio => stream.stream;
  @override
  Future<Doc> settings() async => {'files': path};
  @override
  Future<void> save(String base) async {}
  @override
  Future<List<String>> discover() async => endpoints;
  @override
  Future<void> start() async {}
  @override
  Future<void> stop() async {}
}

void main() {
  test(
    'automatically discovers local gateway without credentials and reconnects',
    () async {
      final dir = await Directory.systemTemp.createTemp('meeting-auto-');
      Future<HttpServer> serve(int port) async {
        final server = await HttpServer.bind(
          InternetAddress.loopbackIPv4,
          port,
        );
        server.listen((r) async {
          expect(r.headers.value('Authorization'), isNull);
          r.response.write(
            jsonEncode(
              r.uri.path == '/health'
                  ? {
                      'status': 'ready',
                      'service': 'rk3588-meeting',
                      'auth_required': false,
                    }
                  : [],
            ),
          );
          await r.response.close();
        });
        return server;
      }

      var server = await serve(0);
      final port = server.port;
      final c = MeetingController(
        recorder: FakeRecorder(dir.path, endpoints: ['http://127.0.0.1:$port']),
      );
      await c.init();
      for (var i = 0; i < 100 && (!c.connected || c.busy); i++) {
        await Future<void>.delayed(const Duration(milliseconds: 20));
      }
      expect(c.connected, true);
      expect(c.base, 'http://127.0.0.1:$port');
      await server.close(force: true);
      await c.poll();
      expect(c.connected, false);
      server = await serve(port);
      await c.poll();
      expect(c.connected, true);
      c.dispose();
      await server.close(force: true);
      await dir.delete(recursive: true);
    },
  );
  test(
    'lost acknowledgement, process restart, ordered recovery and automatic summary',
    () async {
      final dir = await Directory.systemTemp.createTemp('meeting-test-');
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final doc = <String, dynamic>{
        'id': 'a' * 32,
        'next_seq': 0,
        'samples': 0,
        'state': 'recording',
        'segments': [],
        'summary_state': 'idle',
        'summary': '',
      };
      final accepted = <int>[];
      final order = <String>[];
      bool failAck = true, offline = false;
      int summaries = 0;
      server.listen((r) async {
        if (r.method == 'POST') {
          expect(r.contentLength, greaterThanOrEqualTo(0));
        }
        expect(r.headers.value('Authorization'), isNull);
        final body = await r.fold<List<int>>([], (p, e) => p..addAll(e));
        if (offline) {
          r.response.statusCode = 503;
          r.response.write('{"error":"offline"}');
          await r.response.close();
          return;
        }
        if (r.uri.path.endsWith('/chunk')) {
          final seq = int.parse(r.headers.value('X-Sequence')!);
          if (seq == doc['next_seq']) {
            doc['next_seq'] = seq + 1;
            doc['samples'] += body.length ~/ 2;
            accepted.add(seq);
          }
          if (failAck) {
            failAck = false;
            offline = true;
            r.response.write('broken acknowledgement');
            await r.response.close();
            return;
          }
        }
        if (r.uri.path.endsWith('/finish')) {
          order.add('finish');
          doc['state'] = 'done';
          doc['segments'] = [
            {'text': '项目周五完成'},
          ];
        }
        if (r.uri.path.endsWith('/summary')) {
          order.add('summary');
          summaries++;
          doc['summary_state'] = 'running';
        }
        r.response.headers.contentType = ContentType.json;
        r.response.write(
          jsonEncode(
            r.uri.path == '/health'
                ? {
                    'status': 'ready',
                    'service': 'rk3588-meeting',
                    'auth_required': false,
                  }
                : r.uri.path == '/api/meetings' && r.method == 'GET'
                ? [doc]
                : doc,
          ),
        );
        await r.response.close();
      });
      final first = MeetingController(
        recorder: FakeRecorder(dir.path),
        autoDiscovery: false,
      );
      await first.init();
      await first.connect('http://127.0.0.1:${server.port}');
      await first.start('恢复测试');
      await first.enqueue(Uint8List(32000));
      await first.pump();
      await first.enqueue(Uint8List(16000));
      await first.pump();
      expect(accepted, [0]);
      expect((await first.chunks()).length, 2);
      first.dispose();
      offline = false;
      final recovered = MeetingController(
        recorder: FakeRecorder(dir.path),
        autoDiscovery: false,
      );
      await recovered.init();
      expect(recovered.ending, true);
      await recovered.connect(recovered.base);
      expect(recovered.error, '');
      expect(accepted, [0, 1]);
      expect(doc['samples'], 24000);
      expect(order, ['finish', 'summary']);
      expect(summaries, 1);
      expect(await recovered.chunks(), isEmpty);
      expect(await File('${dir.path}/pending/session.json').exists(), false);
      recovered.dispose();
      await server.close(force: true);
      await dir.delete(recursive: true);
    },
  );
}
