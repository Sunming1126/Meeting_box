import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/features/meetings/domain/meeting_list_entry.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/meeting_preparation_page.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/workspace_tabs.dart';

void main() {
  test(
    'merge uses explicit binding, preserves equal titles and transport identity',
    () {
      const local = MeetingListEntry(
        id: 'a',
        title: '例会',
        createdMs: 2,
        source: MeetingSource.phone,
        status: '已保存',
      );
      const copy = MeetingListEntry(
        id: 'remote-a',
        title: '例会',
        createdMs: 2,
        source: MeetingSource.archive,
        status: '已同步',
      );
      const other = MeetingListEntry(
        id: 'a',
        title: '例会',
        createdMs: 3,
        source: MeetingSource.group,
        status: '共享',
      );
      final result = mergeMeetingEntries(
        [local, copy, other, other],
        {'remote-a'},
      );
      expect(result.map((e) => e.key), ['group:a', 'phone:a']);
      expect(mergeMeetingEntries([local, copy], {}).length, 2);
    },
  );

  testWidgets(
    'personal preparation can start without box or account; shared cannot',
    (tester) async {
      tester.view.physicalSize = const Size(800, 1600);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      MeetingPreparation? submitted;
      await tester.pumpWidget(
        MaterialApp(
          home: MeetingPreparationPage(
            intent: MeetingIntent.personal,
            connected: false,
            account: '',
            onStart: (c) async {
              submitted = c;
            },
          ),
        ),
      );
      await tester.enterText(find.byKey(const Key('meeting-title')), '线下讨论');
      await tester.ensureVisible(
        find.byKey(const Key('start-prepared-meeting')),
      );
      await tester.tap(find.byKey(const Key('start-prepared-meeting')));
      await tester.pump();
      expect(submitted?.title, '线下讨论');
      expect(submitted?.intent, MeetingIntent.personal);
      expect(submitted?.members, isEmpty);
      expect(submitted?.boxRecognition, false);
      await tester.tap(find.text('共享范围'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('邀请成员'));
      await tester.pumpAndSettle();
      final button = tester.widget<FilledButton>(
        find.byKey(const Key('start-prepared-meeting')),
      );
      expect(button.onPressed, isNull);
      await tester.ensureVisible(find.textContaining('多人协作需要连接盒子'));
      expect(find.textContaining('多人协作需要连接盒子'), findsOneWidget);
    },
  );

  testWidgets(
    'one meeting list searches and filters starred/pending records',
    (tester) async {
      const rows = [
        MeetingListEntry(
          id: 'a',
          title: '产品评审',
          createdMs: 1000,
          source: MeetingSource.phone,
          status: '已保存',
        ),
        MeetingListEntry(
          id: 'b',
          title: '团队讨论',
          createdMs: 2000,
          source: MeetingSource.group,
          status: '待总结',
          data: {'starred': true, 'searchText': '预算三千元'},
        ),
      ];
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: WorkspaceMeetingsTab(entries: rows, open: (_) {}),
          ),
        ),
      );
      expect(find.text('产品评审'), findsOneWidget);
      expect(find.text('团队讨论'), findsOneWidget);
      await tester.tap(find.text('已标星'));
      await tester.pumpAndSettle();
      expect(find.text('产品评审'), findsNothing);
      await tester.tap(find.text('全部'));
      await tester.enterText(find.byKey(const Key('meeting-search')), '产品');
      await tester.pumpAndSettle();
      expect(find.text('产品评审'), findsOneWidget);
      expect(find.text('团队讨论'), findsNothing);
    },
  );
}
