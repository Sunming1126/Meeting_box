"""One-time responsibility-preserving extraction of the existing Flutter screens."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'apps/meeting_mobile/lib'
def write(path,text):
    p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text.strip()+'\n',encoding='utf-8')
def between(text,a,b=None):return text[text.index(a):text.index(b) if b else len(text)]
def imports(*paths):return '\n'.join("import '"+p+"';" for p in paths)+'\n\n'
P='package:meeting_mobile/'

def main():
    m=(ROOT/'main.dart').read_text(encoding='utf-8');g=(ROOT/'groups.dart').read_text(encoding='utf-8');c=(ROOT/'meeting.dart').read_text(encoding='utf-8')
    assert 'class MeetingApp' in m and 'class MeetingApi' in c
    write('core/types/legacy_document.dart','typedef Doc = Map<String, dynamic>;')
    write('core/errors/meeting_request_error.dart',between(c,'class MeetingRequestError','class MeetingApi'))
    write('core/network/box_api_client.dart',imports('dart:async','dart:convert','dart:io','dart:typed_data',P+'core/errors/meeting_request_error.dart')+between(c,'class MeetingApi','class Recorder'))
    write('core/audio/native_audio_bridge.dart',imports('dart:typed_data','package:flutter/services.dart')+between(c,'class Recorder','class MeetingController'))
    write('features/meetings/application/legacy_meeting_controller.dart',imports('dart:async','dart:convert','dart:io','package:flutter/foundation.dart',P+'core/types/legacy_document.dart',P+'core/errors/meeting_request_error.dart',P+'core/network/box_api_client.dart',P+'core/audio/native_audio_bridge.dart')+between(c,'class MeetingController'))
    write('meeting.dart',"// Compatibility exports for existing clients and recovery tests.\n"+'\n'.join("export '"+p+"';" for p in ['core/types/legacy_document.dart','core/errors/meeting_request_error.dart','core/network/box_api_client.dart','core/audio/native_audio_bridge.dart','features/meetings/application/legacy_meeting_controller.dart']))
    write('app/theme/app_colors.dart',imports('package:flutter/material.dart')+between(m,'const ink','Future<void> main()'))
    fmt=between(m,'String capacity','List<Widget> transcript')+between(m,'String stamp','void copy')
    write('shared/formatters/meeting_format.dart',imports(P+'core/types/legacy_document.dart')+fmt)
    widgets=between(m,'Widget heading','String capacity')+between(m,'List<Widget> transcript','String stamp')+between(m,'void copy')
    write('shared/widgets/meeting_widgets.dart',imports('package:flutter/material.dart','package:flutter/services.dart',P+'app/theme/app_colors.dart',P+'shared/formatters/meeting_format.dart')+widgets)
    header=imports('dart:async','dart:io','package:audioplayers/audioplayers.dart','package:flutter/cupertino.dart','package:flutter/material.dart','package:flutter/services.dart','package:flutter_markdown/flutter_markdown.dart','package:liquid_glass_widgets/liquid_glass_widgets.dart',P+'meeting.dart',P+'groups.dart',P+'app/theme/app_colors.dart',P+'shared/widgets/meeting_widgets.dart',P+'shared/formatters/meeting_format.dart')
    app=between(m,'class MeetingApp','class MeetingHome')
    write('app/meeting_app.dart',header+imports(P+'features/meetings/presentation/pages/meeting_home_page.dart')+app)
    write('app/bootstrap.dart',imports('package:flutter/material.dart','package:liquid_glass_widgets/liquid_glass_widgets.dart',P+'app/meeting_app.dart')+between(m,'Future<void> main()','class MeetingApp').replace('Future<void> main()','Future<void> bootstrap()'))
    write('features/meetings/presentation/pages/meeting_home_page.dart',header+imports(P+'features/summary/presentation/pages/legacy_summary_page.dart',P+'features/playback/presentation/pages/legacy_recording_page.dart')+between(m,'class MeetingHome','class SummaryPage'))
    write('features/summary/presentation/pages/legacy_summary_page.dart',header+imports(P+'features/playback/presentation/pages/legacy_recording_page.dart')+between(m,'class SummaryPage','class RecordingPage'))
    write('features/playback/presentation/pages/legacy_recording_page.dart',header+between(m,'class RecordingPage','Widget heading'))
    write('main.dart',"import 'app/bootstrap.dart';\nexport 'app/meeting_app.dart';\nexport 'features/meetings/presentation/pages/meeting_home_page.dart';\nexport 'features/summary/presentation/pages/legacy_summary_page.dart';\nexport 'features/playback/presentation/pages/legacy_recording_page.dart';\nexport 'shared/widgets/meeting_widgets.dart';\nexport 'shared/formatters/meeting_format.dart';\nexport 'app/theme/app_colors.dart';\n\nFuture<void> main() => bootstrap();")
    shared='features/groups/presentation/widgets/group_widgets.dart'
    gh=between(g,'import ', 'const groupBlue').replace("import 'meeting.dart';", "import '"+P+"meeting.dart';")
    write(shared,gh+between(g,'const groupBlue','class OrganizationPage')+between(g,'class MemberAvatar','class GroupRoomPage'))
    groups=[('organization_page','OrganizationPage','GroupInvitePage',[]),('group_invite_page','GroupInvitePage','MemberAvatar',['organization_page']),('group_room_page','GroupRoomPage','GroupTranscript',['group_result_page']),('group_transcript','GroupTranscript','GroupResult',[]),('group_result_page','GroupResult','GroupRecordings',['group_recordings_page']),('group_recordings_page','GroupRecordings','GroupTrackPage',['group_track_page']),('group_track_page','GroupTrackPage',None,[])]
    for name,start,end,deps in groups:
        add=[P+shared]+[P+'features/groups/presentation/pages/'+d+'.dart' for d in deps]
        if name in ['group_room_page','group_track_page']:add.append(P+'features/groups/presentation/pages/group_transcript.dart')
        write('features/groups/presentation/pages/'+name+'.dart',gh+imports(*add)+between(g,'class '+start,'class '+end if end else None))
    write('groups.dart',"// Existing public screen names remain available during the migration.\n"+'\n'.join("export 'features/groups/presentation/pages/"+x[0]+".dart';" for x in groups)+"\nexport '"+shared+"';")
    print('Extracted network, device bridge, legacy controller, app and individual screens; public compatibility exports retained.')

if __name__=='__main__':main()
