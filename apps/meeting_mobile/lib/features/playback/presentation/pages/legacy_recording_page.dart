import 'dart:async';
import 'dart:io';
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:meeting_mobile/meeting.dart';
import 'package:meeting_mobile/shared/widgets/meeting_widgets.dart';
import 'package:meeting_mobile/shared/formatters/meeting_format.dart';

class RecordingPage extends StatefulWidget {
  const RecordingPage({super.key, required this.api, required this.doc});
  final MeetingApi api;
  final Doc doc;

  @override
  State<RecordingPage> createState() => _RecordingPageState();
}

class _RecordingPageState extends State<RecordingPage> {
  final player = AudioPlayer();
  Directory? cache;
  bool loading = false;
  String error = '';

  Future<void> play() async {
    if (loading) return;
    if (player.state == PlayerState.playing) {
      await player.pause();
      return;
    }
    if (player.state == PlayerState.paused) {
      await player.resume();
      return;
    }
    setState(() {
      loading = true;
      error = '';
    });
    try {
      final directory = cache ??= await Directory.systemTemp.createTemp(
        'meeting_audio_',
      );
      final file = File('${directory.path}/recording.wav');
      try {
        if (!await file.exists()) {
          await widget.api.downloadRecording(widget.doc['id'], file);
        }
        if (mounted) {
          await player.play(DeviceFileSource(file.path, mimeType: 'audio/wav'));
        }
      } catch (_) {
        if (await file.exists()) await file.delete();
        rethrow;
      } finally {
        if (!mounted && await directory.exists()) {
          await directory.delete(recursive: true);
        }
      }
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  void dispose() {
    unawaited(
      player.dispose().whenComplete(() async {
        if (!loading && cache != null && await cache!.exists()) {
          await cache!.delete(recursive: true);
        }
      }),
    );
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final segments = widget.doc['segments'] as List;
    return Scaffold(
      appBar: AppBar(title: const Text('录音与原文')),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          heading('原始录音'),
          const SizedBox(height: 12),
          if (widget.doc['has_audio'] == true)
            StreamBuilder<PlayerState>(
              stream: player.onPlayerStateChanged,
              builder: (_, snapshot) {
                final playing = snapshot.data == PlayerState.playing;
                return FilledButton.tonalIcon(
                  key: const Key('playRecording'),
                  onPressed: loading ? null : play,
                  icon: Icon(
                    playing
                        ? CupertinoIcons.pause_fill
                        : CupertinoIcons.play_fill,
                  ),
                  label: Text(
                    loading
                        ? '正在读取录音'
                        : playing
                        ? '暂停播放'
                        : '播放录音',
                  ),
                );
              },
            )
          else
            const Text('此会议没有保存原始录音'),
          if (error.isNotEmpty) Text(error),
          const SizedBox(height: 24),
          Row(
            children: [
              const Expanded(
                child: Text(
                  '转写原文',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
                ),
              ),
              if (segments.isNotEmpty)
                IconButton(
                  tooltip: '复制原文',
                  icon: const Icon(CupertinoIcons.doc_on_doc),
                  onPressed: () => copy(
                    context,
                    segments
                        .map((s) => '[${stamp(s['start'])}] ${s['text']}')
                        .join('\n'),
                  ),
                ),
            ],
          ),
          if (segments.isEmpty) const Text('暂无转写'),
          ...transcript(segments),
        ],
      ),
    );
  }
}
