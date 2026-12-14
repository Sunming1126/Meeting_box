import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import '../../../../core/network/box_api_client.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../../../shared/widgets/reference_ui.dart';

enum MeetingIntent { personal, group, room }

class MeetingPreparation {
  const MeetingPreparation(
    this.title,
    this.intent,
    this.members,
    this.room,
    this.boxRecognition,
  );
  final String title;
  final MeetingIntent intent;
  final List<String> members;
  final Map<String, dynamic>? room;
  final bool boxRecognition;
}

/// Every start shortcut lands here; network capability and visibility are separate.
class MeetingPreparationPage extends StatefulWidget {
  const MeetingPreparationPage({
    super.key,
    required this.intent,
    required this.connected,
    required this.account,
    required this.onStart,
    this.api,
    this.rooms = const [],
  });
  final MeetingIntent intent;
  final bool connected;
  final String account;
  final MeetingApi? api;
  final List<Map<String, dynamic>> rooms;
  final Future<void> Function(MeetingPreparation) onStart;
  @override
  State<MeetingPreparationPage> createState() => _MeetingPreparationPageState();
}

class _MeetingPreparationPageState extends State<MeetingPreparationPage> {
  late MeetingIntent intent = widget.intent;
  final title = TextEditingController();
  final selected = <String>{};
  List<Map<String, dynamic>> members = [];
  Map<String, dynamic>? room;
  int limit = 1;
  bool busy = false, loading = false, boxRecognition = false;
  String error = '';
  bool get canShare =>
      widget.connected && widget.account.isNotEmpty && widget.api != null;
  @override
  void initState() {
    super.initState();
    if (canShare) loadMembers();
  }

  @override
  void dispose() {
    title.dispose();
    super.dispose();
  }

  Future<void> loadMembers() async {
    setState(() => loading = true);
    try {
      final org = await widget.api!.call('/api/organizations');
      if (!mounted) return;
      setState(() {
        members = (org?['members'] as List? ?? [])
            .map((e) => Map<String, dynamic>.from(e as Map))
            .toList();
        limit = org?['limit'] as int? ?? 1;
      });
    } catch (e) {
      if (mounted) setState(() => error = '成员加载失败：$e');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> start() async {
    FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      error = '';
    });
    try {
      await widget.onStart(
        MeetingPreparation(
          title.text.trim(),
          intent,
          selected.toList(),
          room,
          boxRecognition,
        ),
      );
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> chooseScope() async {
    final choice = await showCupertinoModalPopup<MeetingIntent>(
      context: context,
      builder: (ctx) => CupertinoActionSheet(
        title: const Text('共享范围'),
        actions: [
          for (final option in MeetingIntent.values)
            CupertinoActionSheetAction(
              onPressed: () => Navigator.pop(ctx, option),
              child: Text(switch (option) {
                MeetingIntent.personal => '仅自己',
                MeetingIntent.group => '邀请成员',
                MeetingIntent.room => '会议室成员',
              }),
            ),
        ],
        cancelButton: CupertinoActionSheetAction(
          onPressed: () => Navigator.pop(ctx),
          child: const Text('取消'),
        ),
      ),
    );
    if (choice != null && mounted) {
      setState(() {
        intent = choice;
        if (choice == MeetingIntent.personal) {
          selected.clear();
          room = null;
        } else if (choice == MeetingIntent.group) {
          room = null;
        }
        if (choice != MeetingIntent.personal) boxRecognition = false;
      });
    }
  }

  Future<void> chooseMembers() async {
    if (!canShare) {
      setState(() => error = '多人协作需要连接盒子，并在“我的”登录账号。');
      return;
    }
    if (members.isEmpty && !loading) await loadMembers();
    if (!mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, update) => SafeArea(
          child: SizedBox(
            height: MediaQuery.sizeOf(ctx).height * .65,
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 12, 12),
                  child: Row(
                    children: [
                      const Text(
                        '邀请成员',
                        style: TextStyle(
                          fontSize: 21,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const Spacer(),
                      TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('完成'),
                      ),
                    ],
                  ),
                ),
                Expanded(
                  child: ListView(
                    padding: const EdgeInsets.symmetric(horizontal: 16),
                    children: [
                      if (loading) const LinearProgressIndicator(),
                      for (final m in members.where(
                        (m) => m['account'] != widget.account,
                      ))
                        CheckboxListTile(
                          title: Text('${m['name'] ?? m['account']}'),
                          subtitle: Text('${m['account']}'),
                          value: selected.contains(m['account']),
                          onChanged:
                              selected.length >= limit - 1 &&
                                  !selected.contains(m['account'])
                              ? null
                              : (v) {
                                  setState(() {
                                    if (v == true) {
                                      selected.add(m['account'] as String);
                                    } else {
                                      selected.remove(m['account']);
                                    }
                                    room = null;
                                    intent = selected.isEmpty
                                        ? MeetingIntent.personal
                                        : MeetingIntent.group;
                                  });
                                  update(() {});
                                },
                        ),
                      if (!loading && members.length <= 1)
                        const Text('暂无可邀请成员，请先在“我的 → 团队与群组”加入组织。'),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> chooseRoom() async {
    if (!canShare) {
      setState(() => error = '会议室协作需要连接盒子，并登录账号。');
      return;
    }
    final result = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
          children: [
            const Text(
              '选择会议室',
              style: TextStyle(fontSize: 21, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 12),
            for (final r in widget.rooms.where((r) => r['state'] == 'active'))
              ListTile(
                title: Text('${r['title']}'),
                trailing: const Icon(CupertinoIcons.chevron_right, size: 16),
                onTap: () => Navigator.pop(ctx, r),
              ),
            if (!widget.rooms.any((r) => r['state'] == 'active'))
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 20),
                child: Text('暂无进行中的共享会议。可通过邀请成员发起。'),
              ),
          ],
        ),
      ),
    );
    if (result != null && mounted) {
      setState(() {
        room = result;
        selected.clear();
        intent = MeetingIntent.room;
        boxRecognition = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final shared = intent != MeetingIntent.personal;
    final allowed =
        !shared ||
        canShare &&
            (intent == MeetingIntent.room ? room != null : selected.isNotEmpty);
    final people = room == null
        ? selected.length + 1
        : ((room!['members'] as List?)?.length ?? 1);
    return Scaffold(
      backgroundColor: meetingBackground,
      appBar: AppBar(
        leadingWidth: 92,
        leading: IgnorePointer(
          ignoring: busy,
          child: CupertinoNavigationBarBackButton(
            previousPageTitle: '首页',
            color: meetingBlue,
            onPressed: () => Navigator.maybePop(context),
          ),
        ),
        actions: [
          PopupMenuButton<bool>(
            tooltip: '录音设置',
            icon: const Icon(
              CupertinoIcons.ellipsis,
              size: 23,
              color: meetingBlue,
            ),
            onSelected: (v) => setState(() => boxRecognition = v),
            itemBuilder: (_) => [
              CheckedPopupMenuItem(
                value: false,
                checked: !boxRecognition,
                child: const Text('手机离线识别'),
              ),
              CheckedPopupMenuItem(
                value: true,
                checked: boxRecognition,
                enabled: !shared && canShare,
                child: const Text('盒子语音识别'),
              ),
            ],
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 26),
          child: SizedBox(
            height: 50,
            child: FilledButton(
              key: const Key('start-prepared-meeting'),
              onPressed: busy || !allowed || boxRecognition && !canShare
                  ? null
                  : start,
              style: FilledButton.styleFrom(
                backgroundColor: meetingBlue,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(21),
                ),
              ),
              child: busy
                  ? const SizedBox.square(
                      dimension: 20,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: Colors.white,
                      ),
                    )
                  : Text(
                      shared ? '开始会议' : '开始记录',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
            ),
          ),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 5, 16, 24),
        children: [
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 4),
            child: Text('开始会议', style: referenceTitle),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 6, 4, 23),
            child: Text(
              shared ? ' ' : '个人记录，仅自己可见',
              style: const TextStyle(fontSize: 16, color: meetingSecondary),
            ),
          ),
          AppSurface(
            padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  '会议名称',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 9),
                TextField(
                  key: const Key('meeting-title'),
                  controller: title,
                  maxLength: 100,
                  textInputAction: TextInputAction.done,
                  style: const TextStyle(fontSize: 17),
                  decoration: InputDecoration(
                    hintText: '输入会议名称',
                    counterText: '',
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 10,
                    ),
                    fillColor: const Color(0xffededf3),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: BorderSide.none,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 20),
          GroupedSettings(
            children: [
              SettingsRow(
                icon: CupertinoIcons.layers,
                title: '共享范围',
                value: switch (intent) {
                  MeetingIntent.personal => '仅自己',
                  MeetingIntent.group => '受邀成员',
                  MeetingIntent.room => '会议室成员',
                },
                onTap: busy ? null : chooseScope,
              ),
              SettingsRow(
                icon: CupertinoIcons.placemark,
                title: '会议室',
                value: room == null ? '未关联' : '${room!['title']}',
                onTap: busy ? null : chooseRoom,
                trailing: room == null
                    ? Padding(
                        padding: const EdgeInsets.only(left: 12),
                        child: Text(
                          '选择',
                          style: TextStyle(
                            color: busy ? meetingSecondary : meetingBlue,
                            fontSize: 15,
                          ),
                        ),
                      )
                    : null,
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SettingsRow(
                    icon: CupertinoIcons.person_2,
                    title: '参与者',
                    value: room != null && room!['members'] == null
                        ? '会议室成员'
                        : people == 1
                        ? '仅自己'
                        : '$people人',
                    onTap: busy ? null : chooseMembers,
                    trailing: selected.isEmpty
                        ? const Padding(
                            padding: EdgeInsets.only(left: 12),
                            child: Text(
                              '邀请',
                              style: TextStyle(
                                fontSize: 15,
                                color: meetingBlue,
                              ),
                            ),
                          )
                        : null,
                  ),
                  if (selected.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(left: 37, bottom: 12),
                      child: Wrap(
                        spacing: 7,
                        children: [
                          for (final label in [
                            '我',
                            ...members
                                .where((m) => selected.contains(m['account']))
                                .map((m) => '${m['name'] ?? m['account']}'),
                          ])
                            CircleAvatar(
                              radius: 16,
                              backgroundColor: const Color(0xffe8f1ff),
                              child: Text(
                                label.characters.first,
                                style: const TextStyle(
                                  color: meetingBlue,
                                  fontSize: 14,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                ],
              ),
              SettingsRow(
                icon: CupertinoIcons.rectangle,
                title: '会议设备',
                value: widget.connected ? '已连接' : '未连接',
                valueColor: widget.connected
                    ? const Color(0xff18ad29)
                    : meetingSecondary,
              ),
            ],
          ),
          const SizedBox(height: 22),
          if (shared) ...[
            _note('逐字稿与纪要对所选成员可见'),
            const SizedBox(height: 12),
            _note('个人笔记仍仅自己可见'),
          ] else
            _note('不邀请成员，也可以记录多人现场讨论'),
          if (shared && !canShare)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: _note('多人协作需要连接盒子，并在“我的”登录账号。'),
            ),
          if (error.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Text(
                error,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ),
        ],
      ),
    );
  }

  Widget _note(String text) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 10),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(
          CupertinoIcons.info_circle,
          size: 17,
          color: meetingSecondary,
        ),
        const SizedBox(width: 9),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(
              color: meetingSecondary,
              fontSize: 13,
              height: 1.5,
            ),
          ),
        ),
      ],
    ),
  );
}
