import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/cupertino.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../../../app/app_services.dart';
import '../../../../shared/widgets/text_edit_dialog.dart';
import '../../data/local_meeting_repository.dart';
import '../../domain/local_meeting.dart';
import '../../../transcript/data/transcript_repository.dart';
import '../../../transcript/domain/transcript_segment.dart';
import '../../../transcript/presentation/widgets/local_segment_tile.dart';
import '../../../annotations/data/annotation_repository.dart';
import '../../../summary/data/summary_repository.dart';
import '../../../summary/domain/summary_snapshot.dart';
import '../../../summary/presentation/widgets/local_summary_view.dart';
import '../../../sync/data/sync_repository.dart';
import '../../../transcription/domain/recognition_mode.dart';
import '../../../playback/application/segment_playback_controller.dart';
import '../../../glossary/application/glossary_corrector.dart';

class OfflineMeetingPage extends StatefulWidget {
  const OfflineMeetingPage({
    super.key,
    required this.services,
    required this.meetingId,
  });
  final AppServices services;
  final String meetingId;
  @override
  State<OfflineMeetingPage> createState() => _OfflineMeetingPageState();
}

class _OfflineMeetingPageState extends State<OfflineMeetingPage> {
  AppServices get s => widget.services;
  String get id => widget.meetingId;
  LocalMeeting? meeting;
  List<TranscriptSegment> segments = [];
  Set<String> stars = {};
  List<Map<String, Object?>> notes = [];
  List<SummarySnapshot> summaries = [];
  final playback = SegmentPlaybackController();
  Timer? timer;
  bool busy = false;
  int section = 1;
  Future<void> endMeeting() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('结束会议？'),
        content: const Text('录音和逐字稿会保存在手机；连接盒子后生成总结。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('继续记录'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('结束并保存'),
          ),
        ],
      ),
    );
    if (confirmed == true) {
      await action(() async {
        await s.session.stop();
        await syncIfBound();
      });
    }
  }

  String status = '', syncError = '';
  TranscriptRepository get transcript => TranscriptRepository(s.db);
  AnnotationRepository get annotations => AnnotationRepository(s.db);
  bool get recording => s.session.activeId == id;
  @override
  void initState() {
    super.initState();
    s.session.addListener(reload);
    reload();
    timer = Timer.periodic(const Duration(seconds: 3), (_) => reload());
  }

  @override
  void dispose() {
    timer?.cancel();
    s.session.removeListener(reload);
    playback.dispose();
    super.dispose();
  }

  Future<void> reload() async {
    final m = await LocalMeetingRepository(s.db).get(id);
    final rows = await transcript.list(id);
    final marked = await annotations.stars(id);
    final n = await annotations.notes(id);
    final summary = await SummaryRepository(s.db).list(id);
    final failures = await s.db.rows(
      "SELECT error FROM outbox WHERE meeting_id=? AND error!='' AND state!='acknowledged' ORDER BY revision DESC LIMIT 1",
      [id],
    );
    if (mounted) {
      setState(() {
        meeting = m;
        segments = rows;
        stars = marked;
        notes = n;
        summaries = summary;
        syncError = failures.isEmpty ? '' : failures.single['error'] as String;
      });
    }
  }

  Future<void> action(Future<void> Function() operation) async {
    if (busy) return;
    setState(() {
      busy = true;
      status = '';
    });
    try {
      await operation();
    } catch (e) {
      status = '$e';
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(status)));
      }
    } finally {
      if (mounted) setState(() => busy = false);
      await reload();
    }
  }

  Future<void> editSegment(TranscriptSegment segment) async {
    final value = await editText(context, '修改逐字稿（保留原始识别）', value: segment.text);
    if (value != null) {
      await action(() async {
        await transcript.edit(
          id,
          segment.id,
          value,
          expectedRevision: segment.revision,
        );
      });
    }
  }

  Future<void> note([Map<String, Object?>? old]) async {
    final value = await editText(
      context,
      '个人笔记',
      value: old?['text'] as String? ?? '',
      hint: '仅个人可见，不自动加入AI总结',
    );
    if (value != null) {
      await action(() async {
        await annotations.saveNote(
          id,
          value,
          id: old?['id'] as String?,
          expectedRevision: old?['revision'] as int?,
        );
      });
    }
  }

  Future<void> correct() async {
    final corrector = GlossaryCorrector(s.db);
    final preview = await corrector.preview(id);
    if (!mounted) return;
    if (preview.isEmpty) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('没有匹配的明确错词')));
      return;
    }
    final approved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('预览 ${preview.length} 句纠错'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final p in preview)
                Padding(
                  padding: const EdgeInsets.only(bottom: 16),
                  child: Text('${p.before}\n→ ${p.after}'),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('应用纠错'),
          ),
        ],
      ),
    );
    if (approved == true) await corrector.apply(id, preview);
  }

  Future<void> undoCorrections() async {
    final rows = await s.db.rows(
      "SELECT e.correction_id FROM transcript_edits e WHERE e.meeting_id=? AND e.source='glossary' AND NOT EXISTS(SELECT 1 FROM transcript_edits newer WHERE newer.segment_id=e.segment_id AND newer.revision>e.revision) ORDER BY e.revision DESC LIMIT 1",
      [id],
    );
    if (rows.isEmpty) throw StateError('没有可撤销的词库纠错；后续修改不会被覆盖');
    await GlossaryCorrector(s.db).undo(rows.single['correction_id'] as String);
  }

  Future<void> sync() async {
    await s.box.refresh();
    final endpoint = s.box.endpoint;
    if (endpoint == null) throw StateError(s.box.message);
    if (meeting!.ownerScope == 'local') {
      await SyncRepository(s.db).claimLocal(id, endpoint);
    }
    await s.sync.run(onlyMeeting: id);
    status = s.sync.message;
  }

  @override
  Widget build(BuildContext context) {
    final m = meeting;
    return Scaffold(
      backgroundColor: meetingBackground,
      appBar: AppBar(
        title: Text(m?.title ?? '会议记录'),
        actions: [
          IconButton(
            tooltip: '停止回听',
            onPressed: playback.stop,
            icon: const Icon(CupertinoIcons.stop_circle),
          ),
        ],
      ),
      bottomNavigationBar: recording
          ? SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(24, 12, 24, 16),
                child: Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: busy || s.session.processing
                            ? null
                            : () => action(s.session.toggleMute),
                        icon: Icon(
                          s.session.muted
                              ? CupertinoIcons.mic
                              : CupertinoIcons.pause,
                        ),
                        label: Text(s.session.muted ? '继续收音' : '暂停收音'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: FilledButton(
                        onPressed: busy || s.session.processing
                            ? null
                            : endMeeting,
                        child: const Text('结束会议'),
                      ),
                    ),
                  ],
                ),
              ),
            )
          : null,
      body: m == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(24),
              children: [
                AppSurface(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            recording
                                ? CupertinoIcons.mic_fill
                                : CupertinoIcons.checkmark_circle_fill,
                            color: recording
                                ? const Color(0xffff453a)
                                : const Color(0xff34a86a),
                            size: 18,
                          ),
                          const SizedBox(width: 8),
                          Text(
                            recording
                                ? s.session.muted
                                      ? '收音已暂停'
                                      : '正在记录'
                                : m.state.label,
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          const Spacer(),
                          const Icon(
                            CupertinoIcons.lock,
                            size: 14,
                            color: meetingSecondary,
                          ),
                          const SizedBox(width: 4),
                          const Text(
                            '仅自己',
                            style: TextStyle(
                              fontSize: 12,
                              color: meetingSecondary,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 18),
                      Text(
                        _duration(
                          recording
                              ? s.session.availableSample
                              : m.processedSamples,
                        ),
                        style: const TextStyle(
                          fontSize: 42,
                          fontWeight: FontWeight.w300,
                          letterSpacing: 2,
                        ),
                      ),
                      const SizedBox(height: 10),
                      Text(
                        recording ? '手机离线识别 · 停顿后确认字幕' : '录音与逐字稿已保存在手机',
                        style: const TextStyle(
                          color: meetingSecondary,
                          height: 1.6,
                        ),
                      ),
                      if (busy || s.session.processing)
                        const Padding(
                          padding: EdgeInsets.only(top: 16),
                          child: LinearProgressIndicator(),
                        ),
                      if (m.error.isNotEmpty) Text(m.error),
                      if (status.isNotEmpty) Text(status),
                      if (syncError.isNotEmpty) Text('同步尚未完成：$syncError'),
                      if (!recording && m.state == RecordingState.interrupted)
                        TextButton(
                          onPressed: busy
                              ? null
                              : () => action(() => s.session.recover(id)),
                          child: const Text('恢复识别已保存录音'),
                        ),
                      if (!recording && m.state == RecordingState.saved)
                        Padding(
                          padding: const EdgeInsets.only(top: 12),
                          child: Wrap(
                            spacing: 8,
                            children: [
                              OutlinedButton(
                                onPressed: busy ? null : () => action(sync),
                                child: const Text('同步到当前盒子'),
                              ),
                              FilledButton(
                                onPressed: busy
                                    ? null
                                    : () => action(() async {
                                        await SummaryRepository(
                                          s.db,
                                        ).request(id);
                                        await syncIfBound();
                                      }),
                                child: const Text('重新总结'),
                              ),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),
                SizedBox(
                  width: double.infinity,
                  child: CupertinoSlidingSegmentedControl<int>(
                    groupValue: section,
                    children: const {
                      0: Padding(
                        padding: EdgeInsets.all(10),
                        child: Text('AI 纪要'),
                      ),
                      1: Text('逐字稿'),
                      2: Text('个人笔记'),
                    },
                    onValueChanged: (v) {
                      if (v != null) setState(() => section = v);
                    },
                  ),
                ),
                const SizedBox(height: 20),
                if (section == 0) ...[
                  AppSurface(
                    child: LocalSummaryView(
                      summaries: summaries,
                      currentRevision: m.revision,
                    ),
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    '点击纪要中的原文证据，可核对负责人、日期和决议。',
                    style: TextStyle(
                      color: meetingSecondary,
                      fontSize: 12,
                      height: 1.6,
                    ),
                  ),
                ],
                if (section == 1) ...[
                  Row(
                    children: [
                      Text(
                        '逐字稿 · ${segments.length}段',
                        style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const Spacer(),
                      PopupMenuButton<String>(
                        tooltip: '词库操作',
                        onSelected: (v) =>
                            action(v == 'apply' ? correct : undoCorrections),
                        itemBuilder: (_) => const [
                          PopupMenuItem(value: 'apply', child: Text('词库纠错预览')),
                          PopupMenuItem(value: 'undo', child: Text('撤销最近词库纠错')),
                        ],
                      ),
                    ],
                  ),
                  if (segments.isEmpty)
                    const AppSurface(
                      child: Padding(
                        padding: EdgeInsets.symmetric(vertical: 28),
                        child: Text(
                          '正在聆听。完成的识别段落会显示在这里。',
                          style: TextStyle(color: meetingSecondary),
                        ),
                      ),
                    ),
                  for (final segment in segments)
                    LocalSegmentTile(
                      key: ValueKey(segment.id),
                      segment: segment,
                      starred: stars.contains(segment.id),
                      playable: !s.session.active,
                      onStar: () =>
                          action(() => annotations.toggleStar(id, segment.id)),
                      onEdit: () => editSegment(segment),
                      onUndo: () => action(() async {
                        final op = await transcript.latestEdit(segment.id);
                        if (op == null) throw StateError('该句尚未修改');
                        await transcript.undo(op);
                      }),
                      onPlay: () => action(
                        () => playback.play(
                          m.audioPath,
                          segment.startSample,
                          segment.endSample,
                        ),
                      ),
                    ),
                ],
                if (section == 2) ...[
                  Row(
                    children: [
                      const Text(
                        '仅自己可见',
                        style: TextStyle(color: meetingSecondary),
                      ),
                      const Spacer(),
                      TextButton.icon(
                        onPressed: () => note(),
                        icon: const Icon(CupertinoIcons.add, size: 16),
                        label: const Text('添加笔记'),
                      ),
                    ],
                  ),
                  if (notes.isEmpty)
                    const AppSurface(
                      child: Text(
                        '记下自己的想法，不会自动加入 AI 总结。',
                        style: TextStyle(color: meetingSecondary),
                      ),
                    ),
                  for (final n in notes)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: AppSurface(
                        child: ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text(n['text'] as String),
                          onTap: () => note(n),
                          trailing: IconButton(
                            tooltip: '删除笔记',
                            onPressed: () => action(
                              () => annotations.deleteNote(
                                id,
                                n['id'] as String,
                                n['revision'] as int,
                              ),
                            ),
                            icon: const Icon(CupertinoIcons.trash, size: 18),
                          ),
                        ),
                      ),
                    ),
                ],
                const SizedBox(height: 30),
              ],
            ),
    );
  }

  String _duration(int samples) {
    final seconds = samples ~/ 16000;
    return '${(seconds ~/ 3600).toString().padLeft(2, '0')}:${(seconds ~/ 60 % 60).toString().padLeft(2, '0')}:${(seconds % 60).toString().padLeft(2, '0')}';
  }

  Future<void> syncIfBound() async {
    // Explicitly bind guest records once; later reconnects can safely retry that target.
    if (meeting?.ownerScope != 'local') await s.sync.run(onlyMeeting: id);
  }
}
