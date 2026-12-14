import 'dart:async';
import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/meeting.dart';
import 'package:meeting_mobile/groups.dart';
import 'package:meeting_mobile/app/theme/app_colors.dart';
import 'package:meeting_mobile/shared/widgets/meeting_widgets.dart';
import 'package:meeting_mobile/shared/formatters/meeting_format.dart';

import 'package:meeting_mobile/features/summary/presentation/pages/legacy_summary_page.dart';

class MeetingHome extends StatefulWidget {
  const MeetingHome({super.key, this.controller});
  final MeetingController? controller;

  @override
  State<MeetingHome> createState() => _MeetingHomeState();
}

class _MeetingHomeState extends State<MeetingHome> {
  late final c = widget.controller ?? MeetingController(requireAccount: true);
  final title = TextEditingController();
  final name = TextEditingController();
  final password = TextEditingController();
  final display = TextEditingController();
  static const labels = ['首页', '历史会议', '我的'];
  static const icons = [
    CupertinoIcons.house,
    CupertinoIcons.clock,
    CupertinoIcons.person_crop_circle,
  ];
  int page = 0;
  bool initialized = false;
  bool captions = true;
  bool opening = false;
  bool loadingGroups = false;
  List<Doc> groupInbox = [];
  Timer? groupTimer;

  @override
  void initState() {
    super.initState();
    c.addListener(changed);
    unawaited(init());
    groupTimer = Timer.periodic(
      const Duration(seconds: 2),
      (_) => unawaited(refreshGroups()),
    );
  }

  Future<void> init() async {
    try {
      await c.init();
    } catch (e) {
      c.fail(e);
    } finally {
      if (mounted) setState(() => initialized = true);
    }
  }

  void changed() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    groupTimer?.cancel();
    c.removeListener(changed);
    c.dispose();
    title.dispose();
    name.dispose();
    password.dispose();
    display.dispose();
    super.dispose();
  }

  Future<void> connection() async {
    var address = c.base;
    final result = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('盒子地址'),
        content: TextFormField(
          key: const Key('boxAddress'),
          initialValue: address,
          autocorrect: false,
          keyboardType: TextInputType.url,
          onChanged: (value) => address = value,
          decoration: const InputDecoration(
            hintText: 'http://192.168.50.1:8091',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('取消'),
          ),
          FilledButton(
            key: const Key('connectConfirm'),
            onPressed: () => Navigator.pop(ctx, address),
            child: const Text('连接'),
          ),
        ],
      ),
    );
    if (result != null) await c.connect(result);
  }

  Future<void> stop() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('结束本次会议？'),
        content: const Text('录音上传完成后会自动生成会议总结。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('继续会议'),
          ),
          FilledButton(
            key: const Key('endConfirm'),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('结束并总结'),
          ),
        ],
      ),
    );
    if (confirmed == true) await c.end();
  }

  Future<void> discardPending() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('删除尚未上传的录音？'),
        content: const Text('盒子已收到的内容会用于总结。此操作无法撤销。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('删除并结束'),
          ),
        ],
      ),
    );
    if (confirmed == true) await c.discardPendingAndFinish();
  }

  Future<void> login() async {
    if (name.text.trim().isEmpty || password.text.isEmpty) {
      c.fail('请输入账号和密码');
      return;
    }
    FocusScope.of(context).unfocus();
    await c.login(name.text, password.text, display: display.text);
    if (!mounted || c.account.isEmpty) return;
    name.clear();
    password.clear();
    display.clear();
    setState(() => page = 0);
    if (c.groupsAvailable && c.newAccount) await organization(onboarding: true);
    await refreshGroups();
  }

  Future<void> organization({bool onboarding = false}) =>
      Navigator.of(context).push(
        CupertinoPageRoute<void>(
          builder: (_) => OrganizationPage(api: c.api, onboarding: onboarding),
        ),
      );

  Future<void> refreshGroups() async {
    if (loadingGroups ||
        !c.groupsAvailable ||
        !c.connected ||
        c.account.isEmpty) {
      return;
    }
    loadingGroups = true;
    final account = c.account;
    final base = c.base;
    try {
      final inbox = records(await c.api.call('/api/groups'));
      if (mounted && c.account == account && c.base == base) {
        setState(() => groupInbox = inbox);
      }
    } catch (_) {
      // The box connection indicator and manual refresh cover intermittent outages.
    } finally {
      loadingGroups = false;
    }
  }

  Future<void> startGroup() async {
    if (c.locked || opening || !c.connected) return;
    opening = true;
    try {
      final room = await Navigator.of(context).push<Doc>(
        CupertinoPageRoute(
          builder: (_) => GroupInvitePage(api: c.api, account: c.account),
        ),
      );
      if (mounted && room != null) await showGroup(room);
    } catch (e) {
      c.fail(e);
    } finally {
      opening = false;
    }
  }

  Future<void> showGroup(Doc room) async {
    await Navigator.of(context).push(
      CupertinoPageRoute<void>(
        builder: (_) => GroupRoomPage(
          liveAudio: c.groupAudioWs,
          api: c.api,
          account: c.account,
          initial: room,
          recorder: c.recorder,
        ),
      ),
    );
    if (mounted) await refreshGroups();
  }

  Future<void> openGroup(Doc entry) async {
    if (c.locked || opening || !c.connected) return;
    opening = true;
    try {
      final path = '/api/groups/${entry['id']}';
      final room = await c.api.call(
        entry['state'] == 'active' ? '$path/accept' : path,
        json: entry['state'] == 'active' ? {} : null,
      );
      if (mounted) await showGroup(room);
    } catch (e) {
      c.fail(e);
      await refreshGroups();
    } finally {
      opening = false;
    }
  }

  Widget networkIcon() => IconButton(
    key: const Key('connection'),
    tooltip: '盒子连接',
    onPressed: initialized && !c.locked && !c.pumping ? connection : null,
    icon: Icon(
      c.networkAvailable ? CupertinoIcons.wifi : CupertinoIcons.wifi_slash,
      color: c.networkAvailable ? blue : Colors.blueGrey,
      size: 23,
    ),
  );

  Widget error() => Padding(
    padding: const EdgeInsets.only(top: 12, bottom: 8),
    child: Text(
      c.error,
      key: const Key('error'),
      style: TextStyle(color: Theme.of(context).colorScheme.error),
    ),
  );

  @override
  Widget build(BuildContext context) {
    if (!initialized) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    if (c.requireAccount && c.account.isEmpty) return loginPage();
    return PopScope(
      canPop: !c.recording && !c.ending,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && c.recording) unawaited(stop());
      },
      child: Scaffold(
        extendBody: true,
        appBar: AppBar(
          actions: [if (page == 0) networkIcon(), const SizedBox(width: 12)],
        ),
        body: DecoratedBox(
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [Colors.white, Colors.white, Color(0xffeaf3ff)],
              stops: [0, 0.81, 1],
            ),
          ),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 680),
              child: switch (page) {
                0 => meeting(),
                1 => history(),
                _ => profile(),
              },
            ),
          ),
        ),
        bottomNavigationBar: GlassTabBar.bottom(
          tabs: [
            for (var i = 0; i < labels.length; i++)
              GlassTab(icon: Icon(icons[i]), label: labels[i]),
          ],
          selectedIndex: page,
          onTabSelected: (index) {
            setState(() => page = index);
            if (index == 1) unawaited(refresh());
            if (index == 2 && c.connected) unawaited(c.loadBox());
          },
          selectedIconColor: blue,
          selectedLabelColor: blue,
          unselectedIconColor: ink,
          unselectedLabelColor: ink,
        ),
      ),
    );
  }

  Widget loginPage() => Scaffold(
    appBar: AppBar(actions: [networkIcon(), const SizedBox(width: 12)]),
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 460),
          child: ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.fromLTRB(30, 12, 30, 30),
            children: [
              Align(
                alignment: Alignment.centerLeft,
                child: badge(CupertinoIcons.waveform, large: true),
              ),
              const SizedBox(height: 24),
              heading('盒子会议'),
              const SizedBox(height: 8),
              const Text(
                '本地会议与 AI 纪要',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 6),
              const Text(
                '录音与纪要保留在盒子',
                style: TextStyle(color: Colors.blueGrey),
              ),
              const SizedBox(height: 32),
              AutofillGroup(
                child: Column(
                  children: [
                    TextField(
                      key: const Key('account'),
                      controller: name,
                      maxLength: 64,
                      autocorrect: false,
                      autofillHints: const [AutofillHints.username],
                      textInputAction: TextInputAction.next,
                      decoration: const InputDecoration(
                        labelText: '账号',
                        counterText: '',
                        prefixIcon: Icon(CupertinoIcons.person),
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      key: const Key('password'),
                      controller: password,
                      obscureText: true,
                      maxLength: 128,
                      autocorrect: false,
                      enableSuggestions: false,
                      onSubmitted: (_) {
                        if (c.connected && !c.busy) unawaited(login());
                      },
                      decoration: const InputDecoration(
                        labelText: '密码',
                        hintText: '至少 6 个字符',
                        counterText: '',
                        prefixIcon: Icon(CupertinoIcons.lock),
                      ),
                    ),
                    if (c.groupsAvailable) ...[
                      const SizedBox(height: 12),
                      TextField(
                        key: const Key('displayName'),
                        controller: display,
                        maxLength: 40,
                        textInputAction: TextInputAction.done,
                        onSubmitted: (_) {
                          if (c.connected && !c.busy) unawaited(login());
                        },
                        decoration: const InputDecoration(
                          labelText: '姓名（注册时选填）',
                          counterText: '',
                          prefixIcon: Icon(CupertinoIcons.person_crop_circle),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              if (c.error.isNotEmpty) error(),
              const SizedBox(height: 20),
              FilledButton(
                key: const Key('login'),
                onPressed: c.connected && !c.busy ? login : null,
                child: c.busy
                    ? const SizedBox.square(
                        dimension: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Text('登录 / 注册'),
              ),
              if (!c.connected)
                const Padding(
                  padding: EdgeInsets.only(top: 12),
                  child: Text(
                    '连接盒子后即可登录',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Colors.blueGrey),
                  ),
                ),
            ],
          ),
        ),
      ),
    ),
  );

  ListView pageList(List<Widget> children) => ListView(
    physics: const AlwaysScrollableScrollPhysics(),
    padding: EdgeInsets.fromLTRB(
      24,
      0,
      24,
      MediaQuery.paddingOf(context).bottom + 94,
    ),
    children: children,
  );

  Widget meeting() => pageList([
    heading('盒子会议'),
    const SizedBox(height: 22),
    if (c.groupsAvailable) ...[
      group([
        ListTile(
          key: const Key('startGroup'),
          leading: badge(CupertinoIcons.person_2),
          title: const Text(
            '小组会议',
            style: TextStyle(fontSize: 21, fontWeight: FontWeight.w700),
          ),
          subtitle: const Text('邀请组织成员入会'),
          trailing: const Icon(CupertinoIcons.chevron_right, size: 17),
          onTap: !c.connected || c.locked ? null : startGroup,
        ),
        for (final entry in groupInbox.where(
          (room) => room['state'] == 'active',
        ))
          ListTile(
            leading: badge(CupertinoIcons.bell),
            title: Text(entry['title']),
            subtitle: Text(
              entry['invite'] == 'invited' ? '${entry['host']} 邀请你参加' : '会议进行中',
            ),
            trailing: OutlinedButton(
              onPressed: c.locked ? null : () => openGroup(entry),
              child: Text(entry['invite'] == 'invited' ? '接受邀请' : '进入'),
            ),
          ),
      ]),
      const SizedBox(height: 14),
    ],
    Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xffedf5ff), Color(0xfff7faff)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(26),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              badge(
                c.muted ? CupertinoIcons.mic_slash : CupertinoIcons.waveform,
              ),
              const SizedBox(width: 13),
              Expanded(
                child: Text(
                  c.recording
                      ? '会议进行中'
                      : c.ending
                      ? '正在保存会议'
                      : c.groupsAvailable
                      ? '会议室会议'
                      : '发起会议',
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          if (!c.locked)
            TextField(
              key: const Key('meetingTitle'),
              controller: title,
              maxLength: 100,
              decoration: const InputDecoration(
                labelText: '会议主题（选填）',
                fillColor: Colors.white,
                counterText: '',
              ),
            ),
          if (c.recording) ...[
            Text(
              '${c.current?['title'] ?? ''}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 12),
            LinearProgressIndicator(
              value: c.level,
              borderRadius: BorderRadius.circular(8),
            ),
            const SizedBox(height: 10),
            Text('已录制 ${stamp((c.current?['samples'] ?? 0) / 16000)}'),
            OutlinedButton.icon(
              key: const Key('toggleMic'),
              onPressed: c.toggleMic,
              icon: Icon(
                c.muted ? CupertinoIcons.mic_slash : CupertinoIcons.mic,
              ),
              label: Text(c.muted ? '打开麦克风' : '关闭麦克风'),
            ),
          ],
          SwitchListTile.adaptive(
            key: const Key('liveCaptions'),
            title: const Text('实时转写字幕'),
            contentPadding: EdgeInsets.zero,
            value: captions,
            onChanged: (enabled) => setState(() => captions = enabled),
          ),
          if (c.recording)
            FilledButton(
              key: const Key('endMeeting'),
              onPressed: stop,
              child: const Text('结束会议'),
            )
          else if (c.ending)
            FilledButton(
              key: const Key('retryEnd'),
              onPressed: c.pumping || c.endTask != null ? null : c.end,
              child: const Text('重试保存会议'),
            )
          else
            FilledButton(
              key: const Key('startMeeting'),
              onPressed:
                  c.connected &&
                      !c.locked &&
                      c.current?['summary_state'] != 'running'
                  ? () {
                      FocusScope.of(context).unfocus();
                      unawaited(c.start(title.text));
                    }
                  : null,
              child: const Text('开始新会议'),
            ),
        ],
      ),
    ),
    if (c.error.isNotEmpty) error(),
    if (c.ending && c.pending > 0 && c.error.isNotEmpty && !c.pumping)
      TextButton(onPressed: discardPending, child: const Text('仅保留已上传内容')),
    if (c.recording && captions) ...[
      const SizedBox(height: 24),
      const Text(
        '实时转写',
        style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700),
      ),
      if (c.segments.isEmpty)
        const Padding(
          padding: EdgeInsets.only(top: 12),
          child: Text('等待语音', style: TextStyle(color: Colors.blueGrey)),
        ),
      ...transcript(c.segments),
    ],
    if (c.current != null && !c.locked) ...[
      const SizedBox(height: 18),
      ListTile(
        contentPadding: EdgeInsets.zero,
        leading: badge(CupertinoIcons.doc_text),
        title: Text(c.current!['title']),
        subtitle: Text(meetingState(c.current!)),
        trailing: const Icon(CupertinoIcons.chevron_right, size: 16),
        onTap: () => openMeeting(c.current!),
      ),
    ],
  ]);

  Future<void> refresh() async {
    try {
      if (c.connected) await c.refresh();
    } catch (e) {
      c.fail(e);
    }
  }

  Future<void> openMeeting(Doc doc) async {
    if (opening || c.locked || !c.connected) return;
    opening = true;
    try {
      await c.select(doc);
      if (!mounted) return;
      await Navigator.of(context).push(
        CupertinoPageRoute<void>(
          builder: (_) => SummaryPage(controller: c, meeting: c.current!),
        ),
      );
    } catch (e) {
      c.fail(e);
    } finally {
      opening = false;
    }
  }

  Widget history() => RefreshIndicator(
    onRefresh: () async {
      await refresh();
      await refreshGroups();
    },
    child: pageList([
      heading('历史会议'),
      const SizedBox(height: 18),
      if (c.error.isNotEmpty) error(),
      if (!c.connected)
        OutlinedButton(onPressed: c.autoConnect, child: const Text('重新连接盒子'))
      else if (c.history.isEmpty &&
          groupInbox.every((entry) => entry['state'] == 'active'))
        const Padding(
          padding: EdgeInsets.only(top: 34),
          child: Text(
            '暂无会议记录',
            textAlign: TextAlign.center,
            style: TextStyle(color: Colors.blueGrey),
          ),
        ),
      for (final entry in groupInbox.where((room) => room['state'] != 'active'))
        Padding(
          padding: const EdgeInsets.only(bottom: 9),
          child: group([
            ListTile(
              leading: badge(CupertinoIcons.person_2),
              title: Text(entry['title']),
              subtitle: Text('小组会议 · ${date(entry['created'])}'),
              trailing: const Icon(CupertinoIcons.chevron_right, size: 16),
              onTap: c.locked ? null : () => openGroup(entry),
            ),
          ]),
        ),
      for (final doc in c.history)
        Padding(
          padding: const EdgeInsets.only(bottom: 9),
          child: Material(
            color: mist,
            borderRadius: BorderRadius.circular(17),
            clipBehavior: Clip.antiAlias,
            child: ListTile(
              key: ValueKey('history-${doc['id']}'),
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 14,
                vertical: 5,
              ),
              leading: badge(CupertinoIcons.doc_text),
              title: Text(
                doc['title'],
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              subtitle: Text(
                '${date(doc['created'])}  ·  ${meetingState(doc)}',
              ),
              trailing: const Icon(CupertinoIcons.chevron_right, size: 16),
              enabled: !c.locked,
              onTap: () => openMeeting(doc),
            ),
          ),
        ),
    ]),
  );

  Widget profile() {
    final box = c.box;
    final uptime = Duration(seconds: box?['uptime_seconds'] ?? 0);
    return pageList([
      heading('我的'),
      const SizedBox(height: 20),
      group([
        ListTile(
          leading: badge(CupertinoIcons.person_crop_circle),
          title: Text(
            c.displayName.isEmpty ? c.account : c.displayName,
            key: const Key('profileAccount'),
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
          ),
          subtitle: Text(
            c.displayName == c.account || c.displayName.isEmpty
                ? '当前账号'
                : c.account,
          ),
        ),
      ]),
      if (c.groupsAvailable) ...[
        const SizedBox(height: 12),
        group([
          ListTile(
            leading: const Icon(CupertinoIcons.person_2),
            title: const Text('组织'),
            trailing: const Icon(CupertinoIcons.chevron_right, size: 16),
            onTap: c.connected ? () => organization() : null,
          ),
        ]),
      ],
      const SizedBox(height: 24),
      Row(
        children: [
          const Expanded(
            child: Text(
              '盒子状态',
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            ),
          ),
          IconButton(
            tooltip: '刷新盒子状态',
            onPressed: c.connected ? c.loadBox : null,
            icon: const Icon(CupertinoIcons.refresh),
          ),
        ],
      ),
      group([
        ListTile(
          title: const Text('可用内存'),
          trailing: Text(capacity(box, 'memory_available', 'memory_total')),
        ),
        ListTile(
          title: const Text('可用存储'),
          trailing: Text(capacity(box, 'disk_free', 'disk_total')),
        ),
        ListTile(
          title: const Text('运行时间'),
          trailing: Text(
            box == null ? '—' : '${uptime.inDays} 天 ${uptime.inHours % 24} 小时',
          ),
        ),
      ]),
      const SizedBox(height: 24),
      const Text(
        '设置',
        style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
      ),
      const SizedBox(height: 8),
      group([
        ListTile(
          leading: const Icon(CupertinoIcons.wifi),
          title: const Text('盒子地址'),
          trailing: const Icon(CupertinoIcons.chevron_right, size: 16),
          onTap: c.locked ? null : connection,
        ),
        ListTile(
          leading: const Icon(CupertinoIcons.square_arrow_right),
          title: const Text('退出登录'),
          key: const Key('logout'),
          enabled: !c.locked,
          onTap: () async {
            await c.logout();
            if (mounted && c.account.isEmpty) setState(() => groupInbox = []);
          },
        ),
      ]),
      if (c.error.isNotEmpty) error(),
    ]);
  }
}
