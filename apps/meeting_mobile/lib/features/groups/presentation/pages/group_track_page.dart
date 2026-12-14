import 'dart:async';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/pages/group_transcript.dart';

class GroupTrackPage extends StatefulWidget {
  const GroupTrackPage({
    super.key,
    required this.api,
    required this.id,
    required this.member,
    required this.segments,
  });
  final MeetingApi api;
  final String id;
  final Doc member;
  final List<Doc> segments;

  @override
  State<GroupTrackPage> createState() => _GroupTrackPageState();
}

class _GroupTrackPageState extends State<GroupTrackPage> {
  final player = AudioPlayer();
  Directory? cache;
  bool loading = false;
  String error = '';

  Future<void> play() async {
    setState(() {
      loading = true;
      error = '';
    });
    try {
      if (player.state == PlayerState.playing) {
        await player.pause();
      } else if (player.state == PlayerState.paused) {
        await player.resume();
      } else {
        final dir = cache ??= await Directory.systemTemp.createTemp(
          'group_track_',
        );
        final file = File('${dir.path}/track.wav');
        try {
          final speaker = Uri.encodeQueryComponent(widget.member['account']);
          if (!await file.exists()) {
            await widget.api.downloadAudio(
              '/api/groups/${widget.id}/audio?account=$speaker',
              file,
            );
          }
          if (mounted) {
            await player.play(
              DeviceFileSource(file.path, mimeType: 'audio/wav'),
            );
          }
        } catch (_) {
          if (await file.exists()) await file.delete();
          rethrow;
        } finally {
          if (!mounted && await dir.exists()) await dir.delete(recursive: true);
        }
      }
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  void dispose() {
    unawaited(
      player.dispose().whenComplete(() async {
        final dir = cache;
        if (!loading && dir != null && await dir.exists()) {
          await dir.delete(recursive: true);
        }
      }),
    );
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.member['name'])),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        if (widget.member['has_audio'])
          StreamBuilder<PlayerState>(
            stream: player.onPlayerStateChanged,
            builder: (_, snapshot) => FilledButton.icon(
              onPressed: loading ? null : play,
              icon: Icon(
                snapshot.data == PlayerState.playing
                    ? Icons.pause
                    : Icons.play_arrow,
              ),
              label: Text(
                loading
                    ? '正在读取录音'
                    : snapshot.data == PlayerState.playing
                    ? '暂停播放'
                    : '播放原始录音',
              ),
            ),
          ),
        if (error.isNotEmpty) Text(error),
        const SizedBox(height: 20),
        const Text(
          '转写原文',
          style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 12),
        GroupTranscript(segments: widget.segments),
      ],
    ),
  );
}
