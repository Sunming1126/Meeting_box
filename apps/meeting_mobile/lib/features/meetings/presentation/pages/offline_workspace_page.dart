import 'dart:async';
import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import '../../../../app/app_services.dart';
import '../../../../app/coordinators/workspace_controller.dart';
import '../../../../core/storage/preferences_store.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../domain/meeting_list_entry.dart';
import '../../../groups/presentation/pages/group_room_page.dart';
import '../../../groups/presentation/pages/organization_page.dart';
import '../../../summary/presentation/pages/legacy_summary_page.dart';
import '../../../sync/data/remote_archive_repository.dart';
import '../../../transcription/presentation/pages/model_setup_page.dart';
import '../../../glossary/presentation/pages/glossary_page.dart';
import 'box_recording_page.dart';
import 'meeting_preparation_page.dart';
import 'offline_meeting_page.dart';
import 'remote_archive_page.dart';
import 'workspace_tabs.dart';
import 'workspace_settings_pages.dart';

/// Unified product shell. Transport-specific controllers stay behind its routes.
class OfflineWorkspacePage extends StatefulWidget {
  const OfflineWorkspacePage({
    super.key,
    required this.services,
    this.controller,
  });
  final AppServices services;
  final WorkspaceController? controller;
  @override
  State<OfflineWorkspacePage> createState() => _OfflineWorkspacePageState();
}

class _OfflineWorkspacePageState extends State<OfflineWorkspacePage> {
  late final workspace =
      widget.controller ?? WorkspaceController(widget.services);
  AppServices get s => widget.services;
  int tab = 0;
  bool opening = false;
  @override
  void initState() {
    super.initState();
    if (widget.controller == null) unawaited(workspace.init());
  }

  @override
  void dispose() {
    if (widget.controller == null) workspace.dispose();
    super.dispose();
  }

  Future<void> openPage(Widget page) async {
    await Navigator.push(
      context,
      CupertinoPageRoute<void>(builder: (_) => page),
    );
    await workspace.refresh();
  }

  void message(Object e) {
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> prepare(MeetingIntent intent) async {
    if (s.session.active ||
        workspace.legacy.recording ||
        workspace.legacy.ending ||
        workspace.legacy.pending > 0) {
      resume();
      return;
    }
    await openPage(
      MeetingPreparationPage(
        intent: intent,
        connected: s.box.connected,
        account: workspace.legacy.account,
        api: workspace.legacy.connected ? workspace.legacy.api : null,
        rooms: workspace.groups,
        onStart: start,
      ),
    );
  }

  Future<void> start(MeetingPreparation config) async {
    if (s.session.active ||
        workspace.legacy.recording ||
        workspace.legacy.ending ||
        workspace.legacy.pending > 0) {
      throw StateError('请先结束当前会议');
    }
    final c = workspace.legacy;
    Widget page;
    if (config.intent == MeetingIntent.personal && !config.boxRecognition) {
      final id = await s.session.begin(
        config.title,
        ownerScope: s.box.localOwnerScope ?? 'local',
      );
      page = OfflineMeetingPage(services: s, meetingId: id);
    } else if (config.intent == MeetingIntent.personal) {
      await c.start(config.title);
      if (!c.recording) {
        throw StateError(c.error.isEmpty ? '盒子未能开始会议，请检查连接' : c.error);
      }
      page = BoxRecordingPage(controller: c);
    } else {
      final room = config.intent == MeetingIntent.room
          ? await c.api.call(
              '/api/groups/${config.room!['id']}/accept',
              json: {},
            )
          : await c.api.call(
              '/api/groups',
              json: {
                'members': config.members,
                'title': config.title,
                'client_created': DateTime.now().millisecondsSinceEpoch / 1000,
              },
            );
      page = GroupRoomPage(
        api: c.api,
        account: c.account,
        initial: room,
        recorder: c.recorder,
        liveAudio: c.groupAudioWs,
      );
    }
    if (!mounted) {
      return;
    }
    Navigator.pop(
      context,
    ); // replace preparation after actual creation succeeds
    unawaited(openPage(page));
  }

  void resume() {
    if (s.session.activeId != null) {
      unawaited(
        openPage(
          OfflineMeetingPage(services: s, meetingId: s.session.activeId!),
        ),
      );
    } else if (workspace.legacy.current != null) {
      unawaited(openPage(BoxRecordingPage(controller: workspace.legacy)));
    } else {
      message('当前操作尚未结束，请稍后重试');
    }
  }

  Future<void> showGroup(Map<String, dynamic> r) async {
    if (s.session.active ||
        workspace.legacy.recording ||
        workspace.legacy.ending ||
        workspace.legacy.pending > 0) {
      message('请先结束当前会议再加入');
      return;
    }
    final c = workspace.legacy;
    final room = await c.api.call(
      '/api/groups/${r['id']}${r['state'] == 'active' ? '/accept' : ''}',
      json: r['state'] == 'active' ? {} : null,
    );
    if (mounted) {
      await openPage(
        GroupRoomPage(
          api: c.api,
          account: c.account,
          initial: room,
          recorder: c.recorder,
          liveAudio: c.groupAudioWs,
        ),
      );
    }
  }

  Future<void> join() async {
    await workspace.refresh();
    if (!mounted) {
      return;
    }
    if (!workspace.legacy.connected || workspace.legacy.account.isEmpty) {
      await openPage(WorkspaceAccountPage(controller: workspace));
      return;
    }
    final room = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.all(24),
          children: [
            const Text(
              '加入会议',
              style: TextStyle(fontSize: 26, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 16),
            if (!workspace.groups.any((r) => r['state'] == 'active'))
              const Text('暂无进行中的会议邀请'),
            for (final r in workspace.groups.where(
              (r) => r['state'] == 'active',
            ))
              ListTile(
                title: Text('${r['title']}'),
                subtitle: const Text('受邀共享会议'),
                trailing: const Icon(CupertinoIcons.chevron_right),
                onTap: () => Navigator.pop(ctx, r),
              ),
          ],
        ),
      ),
    );
    if (room != null) {
      try {
        await showGroup(room);
      } catch (e) {
        message(e);
      }
    }
  }

  Future<void> openEntry(MeetingListEntry entry) async {
    if (opening) return;
    opening = true;
    try {
      switch (entry.source) {
        case MeetingSource.phone:
          await openPage(OfflineMeetingPage(services: s, meetingId: entry.id));
        case MeetingSource.archive:
          final scope = s.box.localOwnerScope;
          if (scope == null) throw StateError('请连接原盒子并登录原账号');
          final repo = RemoteArchiveRepository(PreferencesStore(s.db), scope);
          var detail = await repo.cached(entry.id);
          if (s.box.endpoint != null) {
            try {
              detail = await repo.fetch(s.box.endpoint!, entry.id);
            } catch (_) {
              if (detail == null) rethrow;
            }
          }
          if (detail == null) throw StateError('尚未缓存此会议，请连接原盒子');
          if (mounted) await openPage(RemoteArchiveDetail(detail: detail));
        case MeetingSource.box:
          final c = workspace.legacy;
          await c.select(entry.data);
          if (c.current?['id'] != entry.id) throw StateError('请先结束当前会议');
          if (mounted) {
            await openPage(SummaryPage(controller: c, meeting: c.current!));
          }
        case MeetingSource.group:
          await showGroup(entry.data);
      }
    } catch (e) {
      message(e);
    } finally {
      opening = false;
    }
  }

  Future<void> team() async {
    if (!workspace.legacy.connected || workspace.legacy.account.isEmpty) {
      await openPage(WorkspaceAccountPage(controller: workspace));
      return;
    }
    await openPage(OrganizationPage(api: workspace.legacy.api));
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: workspace,
    builder: (context, _) => Scaffold(
      extendBody: true,
      backgroundColor: meetingBackground,
      body: SafeArea(
        bottom: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 700),
            child: RefreshIndicator(
              onRefresh: workspace.refresh,
              child: Column(
                children: [
                  if (workspace.error.isNotEmpty)
                    MaterialBanner(
                      content: Text(
                        workspace.error,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                      actions: [
                        TextButton(
                          onPressed: workspace.refresh,
                          child: const Text('重试'),
                        ),
                      ],
                    ),
                  Expanded(
                    child: IndexedStack(
                      index: tab,
                      children: [
                        WorkspaceHomeTab(
                          controller: workspace,
                          prepare: prepare,
                          join: join,
                          open: openEntry,
                          resume: resume,
                          showAll: () => setState(() => tab = 1),
                        ),
                        WorkspaceMeetingsTab(
                          entries: workspace.entries,
                          open: openEntry,
                          create: () => prepare(MeetingIntent.personal),
                        ),
                        WorkspaceProfileTab(
                          controller: workspace,
                          account: () => openPage(
                            WorkspaceAccountPage(controller: workspace),
                          ),
                          device: () => openPage(
                            WorkspaceDevicePage(controller: workspace),
                          ),
                          models: () => openPage(ModelSetupPage(services: s)),
                          glossary: () => openPage(GlossaryPage(db: s.db)),
                          team: team,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
      bottomNavigationBar: GlassTabBar.bottom(
        tabs: const [
          GlassTab(icon: Icon(CupertinoIcons.house), label: '首页'),
          GlassTab(icon: Icon(CupertinoIcons.waveform), label: '会议'),
          GlassTab(icon: Icon(CupertinoIcons.person_crop_circle), label: '我的'),
        ],
        selectedIndex: tab,
        onTabSelected: (v) {
          setState(() => tab = v);
          if (v == 1) unawaited(workspace.refresh());
        },
        selectedIconColor: meetingBlue,
        indicatorColor: const Color(0x24007aff),
        selectedLabelColor: meetingBlue,
        unselectedIconColor: const Color(0xff303640),
        unselectedLabelColor: const Color(0xff303640),
      ),
    ),
  );
}
