import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data' show BytesBuilder;

import 'package:flutter/cupertino.dart' show CupertinoIcons;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/widgets/group_widgets.dart';
import 'package:meeting_mobile/features/groups/presentation/pages/group_result_page.dart';
import 'package:meeting_mobile/features/groups/presentation/pages/group_transcript.dart';

class GroupRoomPage extends StatefulWidget {
  const GroupRoomPage({
    super.key,
    required this.api,
    required this.account,
    required this.initial,
    required this.recorder,
    this.liveAudio = false,
  });
  final MeetingApi api;
  final String account;
  final Doc initial;
  final Recorder recorder;
  final bool liveAudio;

  @override
  State<GroupRoomPage> createState() => _GroupRoomPageState();
}

class _GroupRoomPageState extends State<GroupRoomPage> {
  late Doc room = widget.initial;
  late int sequence = room['next_seq'] ?? 0;
  int cursor = 0;
  bool muted = true,
      micReady = false,
      changing = false,
      polling = false,
      transmitting = false;
  bool captions = true, ending = false;
  String error = '';
  Timer? clock;
  StreamSubscription<Uint8List>? subscription;
  final queue = <Uint8List>[];
  final archive = BytesBuilder(copy: false);
  WebSocket? voice;
  HttpClient? dialer;
  bool connectingVoice = false;
  Future<void>? uploadTask;
  Future<void>? stopTask;
  bool sealed = false;

  String get path => '/api/groups/${room['id']}';
  bool get host => room['host'] == widget.account;
  bool get active => room['state'] == 'active' && room['invite'] == 'present';

  @override
  void initState() {
    super.initState();
    clock = Timer.periodic(
      const Duration(milliseconds: 650),
      (_) => unawaited(poll()),
    );
    unawaited(poll());
    if (active && widget.liveAudio) unawaited(connectVoice());
  }

  Future<void> connectVoice() async {
    if (!mounted || !active || voice != null || connectingVoice) return;
    connectingVoice = true;
    final base = Uri.parse(widget.api.base);
    final endpoint = base.replace(
      scheme: base.scheme == 'https' ? 'wss' : 'ws',
      path: '$path/live',
    );
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 3);
    dialer = client;
    final timeout = Timer(
      const Duration(seconds: 4),
      () => client.close(force: true),
    );
    try {
      final socket = await WebSocket.connect(
        endpoint.toString(),
        customClient: client,
        headers: {'Authorization': 'Bearer ${widget.api.token}'},
        compression: CompressionOptions.compressionOff,
      );
      if (!mounted || !active) {
        unawaited(socket.close());
        return;
      }
      voice = socket..pingInterval = const Duration(seconds: 5);
      void disconnected() {
        if (voice == socket) voice = null;
        client.close(force: true);
      }

      socket.listen(
        (event) {
          if (!mounted ||
              !active ||
              voice != socket ||
              event is! List<int> ||
              event.length < 4) {
            return;
          }
          final frame = event is Uint8List ? event : Uint8List.fromList(event);
          final size = (frame[0] << 8) | frame[1];
          final offset = size + 2;
          if (size == 0 ||
              offset >= frame.length ||
              (frame.length - offset).isOdd) {
            return;
          }
          unawaited(
            playFrame(
              utf8.decode(frame.sublist(2, offset)),
              Uint8List.sublistView(frame, offset),
            ),
          );
        },
        onError: (Object _) => disconnected(),
        onDone: disconnected,
        cancelOnError: true,
      );
    } catch (_) {
      client.close(force: true);
    } finally {
      timeout.cancel();
      if (voice == null && identical(dialer, client)) dialer = null;
      connectingVoice = false;
    }
  }

  void disconnectVoice() {
    final socket = voice;
    voice = null;
    dialer?.close(force: true);
    dialer = null;
    if (socket != null) unawaited(socket.close());
  }

  Future<void> playFrame(String account, Uint8List pcm) async {
    try {
      await Recorder.methods.invokeMethod<void>('playGroupAudio', {
        'account': account,
        'pcm': pcm,
      });
    } on PlatformException catch (e) {
      if (mounted) setState(() => error = e.message ?? '语音播放失败');
    }
  }

  void captureFrame(Uint8List pcm) {
    if (pcm.isEmpty || !mounted) return;
    {
      final socket = voice;
      if (widget.liveAudio &&
          socket != null &&
          socket.readyState == WebSocket.open) {
        socket.add(pcm);
      }
      final remaining = 32000 - archive.length;
      if (pcm.length >= remaining) {
        archive.add(Uint8List.sublistView(pcm, 0, remaining));
        queue.add(archive.takeBytes());
        if (remaining < pcm.length) {
          archive.add(Uint8List.sublistView(pcm, remaining));
        }
      } else {
        archive.add(pcm);
      }
    }
    if (queue.length == 120) {
      setState(() => error = '录音暂无法上传，麦克风已暂停');
      unawaited(stopCapture());
    }
    if (queue.isNotEmpty) unawaited(upload());
  }

  Future<void> poll() async {
    if (!mounted || polling || changing || ending) return;
    polling = true;
    try {
      final pullAudio = active && (!widget.liveAudio || voice == null);
      final next =
          (await widget.api.call(pullAudio ? '$path?cursor=$cursor' : path))
              as Doc;
      if (!mounted) return;
      final wasActive = active;
      cursor = next['cursor'] ?? cursor;
      setState(() => room = next);
      if (wasActive && !active) {
        disconnectVoice();
        await stopCapture();
      }
      if (room['state'] == 'closing') await seal();
      if (!active) return;
      if (pullAudio && voice == null) {
        for (final frame in records(next['frames'])) {
          await playFrame(frame['account'], base64Decode(frame['pcm']));
        }
      }
      if (widget.liveAudio) unawaited(connectVoice());
      if (queue.isNotEmpty) unawaited(upload());
    } catch (e) {
      if (!mounted) return;
      setState(
        () => error = e is MeetingRequestError && e.status == 404
            ? '你已离开此会议'
            : e.toString(),
      );
      if (e is MeetingRequestError && e.status == 404) {
        clock?.cancel();
        disconnectVoice();
        await stopCapture();
        if (mounted) Navigator.maybePop(context);
      }
    } finally {
      polling = false;
    }
  }

  Future<void> upload() {
    return uploadTask ??= drain().whenComplete(() => uploadTask = null);
  }

  Future<void> drain() async {
    if (queue.isEmpty) return;
    if (mounted) setState(() => transmitting = true);
    try {
      while (queue.isNotEmpty &&
          mounted &&
          (active || room['state'] == 'closing')) {
        final response = await widget.api.call(
          '$path/chunk',
          pcm: queue.first,
          seq: sequence,
          archiveOnly: widget.liveAudio,
        );
        sequence = response['next_seq'];
        queue.removeAt(0);
      }
    } catch (e) {
      if (mounted) setState(() => error = '录音待上传：$e');
    } finally {
      if (mounted) setState(() => transmitting = false);
    }
  }

  Future<void> toggleMic() async {
    if (changing || !active) return;
    setState(() {
      changing = true;
      error = '';
    });
    final next = !muted;
    try {
      if (!micReady) {
        subscription = widget.recorder.audio.listen(
          captureFrame,
          onError: (Object e) {
            if (mounted) setState(() => error = e.toString());
          },
        );
        try {
          if (widget.liveAudio) {
            await widget.recorder.startLive();
          } else {
            await widget.recorder.start();
          }
          micReady = true;
        } catch (_) {
          await subscription?.cancel();
          subscription = null;
          rethrow;
        }
      } else {
        await widget.recorder.mute(next);
      }
      muted = next;
      await widget.api.call('$path/mic', json: {'muted': muted});
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => changing = false);
    }
  }

  Future<void> stopCapture() =>
      stopTask ??= finishCapture().whenComplete(() => stopTask = null);

  Future<void> finishCapture() async {
    if (micReady) {
      await widget.recorder.stop();
      micReady = false;
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
    await subscription?.cancel();
    subscription = null;
    if (archive.isNotEmpty) queue.add(archive.takeBytes());
    muted = true;
    await Recorder.methods.invokeMethod<void>('stopGroupAudio');
  }

  Future<void> seal() async {
    if (sealed) return;
    await upload();
    if (queue.isNotEmpty) return;
    await widget.api.call('$path/seal', json: {});
    sealed = true;
  }

  Future<void> exit() async {
    if (!active || ending) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(host ? '结束小组会议？' : '离开小组会议？'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('确认'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => ending = true);
    try {
      await stopCapture();
      await upload();
      if (queue.isNotEmpty) throw Exception('还有录音待上传，请恢复连接后再试。');
      final next = await widget.api.call(
        '$path/${host ? 'end' : 'leave'}',
        json: {},
      );
      if (!mounted) return;
      disconnectVoice();
      if (!host) {
        setState(() => room = next);
        Navigator.pop(context);
      } else {
        setState(() => room = next);
        if (room['state'] == 'closing') await seal();
      }
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => ending = false);
    }
  }

  void members() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
        child: ListView(
          shrinkWrap: true,
          children: [
            Row(
              children: [
                const Expanded(
                  child: Text(
                    '会议成员',
                    style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700),
                  ),
                ),
                IconButton(
                  tooltip: '关闭成员列表',
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(CupertinoIcons.xmark),
                ),
              ],
            ),
            for (final member in records(room['members']))
              if (member['state'] != 'removed')
                ListTile(
                  leading: MemberAvatar(name: member['name'], small: true),
                  title: Text(member['name']),
                  subtitle: Text(switch (member['state']) {
                    'present' => member['muted'] ? '已静音' : '麦克风开启',
                    'left' => '已离开',
                    _ => '等待加入',
                  }),
                  trailing: host && member['account'] != widget.account
                      ? TextButton(
                          onPressed: () async {
                            try {
                              await widget.api.call(
                                '$path/remove',
                                json: {'account': member['account']},
                              );
                              if (context.mounted) Navigator.pop(context);
                              await poll();
                            } catch (e) {
                              if (mounted) setState(() => error = e.toString());
                            }
                          },
                          child: const Text('移除'),
                        )
                      : null,
                ),
          ],
        ),
      ),
    );
  }

  @override
  void dispose() {
    clock?.cancel();
    disconnectVoice();
    unawaited(stopCapture());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!active) {
      return GroupResult(
        api: widget.api,
        account: widget.account,
        room: room,
        onRetry: () async {
          await widget.api.call('$path/end', json: {});
          await poll();
        },
      );
    }
    final people = records(
      room['members'],
    ).where((m) => m['state'] == 'present').toList();
    final elapsed = room['elapsed'] as num? ?? 0;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) unawaited(exit());
      },
      child: Scaffold(
        appBar: AppBar(
          automaticallyImplyLeading: false,
          title: Column(
            children: [
              Text(room['title'], overflow: TextOverflow.ellipsis),
              Text(
                groupTime(elapsed),
                style: const TextStyle(fontSize: 13, color: Colors.blueGrey),
              ),
            ],
          ),
          centerTitle: true,
          actions: [
            TextButton(
              onPressed: ending ? null : exit,
              child: Text(
                host ? '结束' : '离开',
                style: const TextStyle(color: Colors.redAccent),
              ),
            ),
          ],
        ),
        body: Padding(
          padding: const EdgeInsets.fromLTRB(22, 12, 22, 8),
          child: Column(
            children: [
              Expanded(
                flex: 3,
                child: Center(
                  child: SingleChildScrollView(
                    child: Wrap(
                      alignment: WrapAlignment.center,
                      spacing: 10,
                      runSpacing: 10,
                      children: [
                        for (final member in people)
                          Container(
                            width: people.length == 1 ? 200 : 144,
                            padding: const EdgeInsets.symmetric(
                              horizontal: 8,
                              vertical: 21,
                            ),
                            decoration: BoxDecoration(
                              color: groupSurface,
                              borderRadius: BorderRadius.circular(24),
                            ),
                            child: Column(
                              children: [
                                MemberAvatar(
                                  name: member['name'],
                                  muted: member['account'] == widget.account
                                      ? muted
                                      : member['muted'],
                                  host: member['account'] == room['host'],
                                ),
                                const SizedBox(height: 10),
                                Text(
                                  member['name'],
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              ),
              if (error.isNotEmpty)
                Text(error, style: const TextStyle(color: Colors.redAccent)),
              if (captions)
                Expanded(
                  flex: 2,
                  child: Align(
                    alignment: Alignment.bottomCenter,
                    child: SizedBox(
                      width: double.infinity,
                      child: Material(
                        color: groupSurface,
                        borderRadius: BorderRadius.circular(23),
                        clipBehavior: Clip.antiAlias,
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                '实时文字',
                                style: TextStyle(fontWeight: FontWeight.w700),
                              ),
                              const SizedBox(height: 8),
                              Expanded(
                                child: GroupTranscript(
                                  segments: records(room['segments']),
                                  live: true,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
        bottomNavigationBar: SafeArea(
          minimum: const EdgeInsets.fromLTRB(18, 10, 18, 8),
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: groupSurface,
              borderRadius: BorderRadius.circular(30),
              border: Border.all(color: Colors.white, width: 2),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceEvenly,
              children: [
                tool(
                  muted ? CupertinoIcons.mic_slash : CupertinoIcons.mic,
                  muted ? '打开麦克风' : '静音',
                  changing || ending ? null : toggleMic,
                ),
                tool(CupertinoIcons.person_2, '成员 ${people.length}', members),
                tool(
                  CupertinoIcons.text_bubble,
                  captions ? '隐藏文字' : '实时文字',
                  () => setState(() => captions = !captions),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget tool(IconData icon, String label, VoidCallback? onTap) => TextButton(
    onPressed: onTap,
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 24),
        const SizedBox(height: 4),
        Text(label, style: const TextStyle(fontSize: 12)),
      ],
    ),
  );
}
