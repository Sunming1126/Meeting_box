from pathlib import Path
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT=Path(r'C:\Users\sun\Desktop\myprojects\RK3588')
OUT=ROOT/'docs/RK3588盒子使用与维护交接教程.docx'
d=Document(); sec=d.sections[0]
sec.page_width=Cm(21);sec.page_height=Cm(29.7)
sec.top_margin=sec.bottom_margin=Cm(1.9);sec.left_margin=sec.right_margin=Cm(2.1)
sec.header_distance=sec.footer_distance=Cm(.8)
styles=d.styles
for name in ['Normal','Body Text','List Bullet','List Number']:
 s=styles[name];s.font.name='Calibri';s.font.size=Pt(10.5)
 s.element.rPr.rFonts.set(qn('w:eastAsia'),'宋体')
 s.paragraph_format.space_after=Pt(5);s.paragraph_format.line_spacing=1.16
for name,size in [('Title',25),('Heading 1',17),('Heading 2',12),('Heading 3',11)]:
 s=styles[name];s.font.name='Calibri';s.font.size=Pt(size);s.font.color.rgb=RGBColor.from_string('17365D')
 s.element.rPr.rFonts.set(qn('w:eastAsia'),'黑体')
 s.paragraph_format.space_before=Pt(9);s.paragraph_format.space_after=Pt(6)
code_style=styles.add_style('Command',1);code_style.font.name='Consolas';code_style.font.size=Pt(8.5)
code_style.element.rPr.rFonts.set(qn('w:eastAsia'),'微软雅黑')
code_style.paragraph_format.space_after=Pt(0);code_style.paragraph_format.line_spacing=1.05
header=sec.header.paragraphs[0];header.text='RK3588 本地会议纪要系统  |  使用与维护交接'
header.runs[0].font.size=Pt(8);header.runs[0].font.color.rgb=RGBColor.from_string('666666')
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
footer.add_run('内部交接资料  ·  第 ')
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field);footer.add_run(' 页')
for r in footer.runs:r.font.size=Pt(8)

def p(t,style=None):return d.add_paragraph(t,style)
def h(t):d.add_heading(t,2)
def page(t):d.add_page_break();d.add_heading(t,1)
def bullets(items):
 for t in items:p(t,'List Bullet')
def code(t):
 lines=t.strip('\n').splitlines()
 for i,line in enumerate(lines):
  para=p(line or ' ','Command');para.paragraph_format.keep_with_next=i<len(lines)-1
  shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'F2F4F7');para._p.get_or_add_pPr().append(shade)
 p('').paragraph_format.space_after=Pt(0)
def table(headers,rows,widths=None):
 t=d.add_table(rows=1,cols=len(headers));t.style='Table Grid';t.autofit=False
 for i,x in enumerate(headers):t.rows[0].cells[i].text=x
 repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
 for row in rows:
  cells=t.add_row().cells
  for i,x in enumerate(row):cells[i].text=x
 for ri,row in enumerate(t.rows):
  row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
  for i,c in enumerate(row.cells):
   if widths:c.width=Cm(widths[i])
   for para in c.paragraphs:
    para.paragraph_format.space_after=Pt(3);para.paragraph_format.space_before=Pt(3)
    for run in para.runs:run.font.size=Pt(9)
   if ri==0:
    sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7EDF5');c._tc.get_or_add_tcPr().append(sh)
    for run in c.paragraphs[0].runs:run.bold=True
 return t
def link(label,url):
 para=d.add_paragraph();para.add_run(label+'：')
 rel=para.part.relate_to(url,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',is_external=True)
 node=OxmlElement('w:hyperlink');node.set(qn('r:id'),rel)
 r=OxmlElement('w:r');prop=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'0563C1');prop.append(color);r.append(prop)
 text=OxmlElement('w:t');text.text=url;r.append(text);node.append(r);para._p.append(node)

d.add_heading('RK3588 盒子\n使用与维护交接教程',0)
p('适用：Windows 电脑 + SinzOS / openKylin 盒子', 'Subtitle')
p('版本：V1.0    编制日期：2026年11月21日    对象：首次接手设备的同事')
h('先看这一页')
p('已有盒子已经装好远程桌面和模型。日常使用无需重新安装系统、刷机或重装模型；优先按第3章连接USB并打开桌面。只有换电脑或重新安装盒子环境时，才需要执行驱动、软件安装部分。')
table(['项目','本项目实际配置'],[
 ('设备与系统','RK3588 / 8GB内存 / ARM64 Linux；SinzOS by openKylin 2.0 SP1'),
 ('USB设备序列号','1f25a7cf58fbe098（其他盒子以 adb devices 输出为准）'),
 ('盒子账号','sinz；登录密码由负责人单独交接，不使用旧记录中的初始密码'),
 ('桌面方案','x11vnc + websockify + noVNC；在电脑浏览器中操作盒子桌面'),
 ('模型方案','Qwen3.5-2B / RKLLM NPU；SenseVoice / CPU；由Docker容器运行'),
 ('项目主目录',r'C:\Users\sun\Desktop\myprojects\RK3588'),
 ('当前自启策略','模型、桌面、SSH和公网隧道均已配置自启；公网访问仍依赖盒子联网')],[3,13.8])
h('阅读路线')
p('2. 驱动与ADB工具 → 3. USB连接 → 4–5. noVNC安装配置 → 6. 联网与日常使用 → 7. 公网和模型 → 8–9. 故障处理 → 10. 交接清单与资料来源。')
h('交接时的状态说明')
p('2026年11月21日检查：本地模型和语音服务已自动启动；盒子未连上Wi-Fi，oppo find x8热点认证多次超时，公网网页/API曾返回502。该网络问题尚未确认解决，不应把“服务已启动”当作“公网已连通”。')
p('本文区分“电脑PowerShell”与“盒子Linux终端”。代码中的占位文字必须替换；登录密码、Wi-Fi密码、API Key和VNC密码分别交接。')

page('2　首次使用：准备工具与安装USB驱动')
h('2.1 硬件连接')
bullets(['用匹配的电源给盒子供电，等待系统启动。','使用能够传输数据的USB线，将电脑连接到盒子的USB Device / OTG调试口；具体接口位置以设备标识或厂家手册为准。普通USB主机口或仅充电线不能代替调试口。','本教程连接的是已运行Linux系统的盒子，不需要按Recovery键进入刷机模式。'])
h('2.2 下载ADB命令行工具（装在Windows电脑）')
link('Google官方Platform-Tools下载说明','https://developer.android.com/tools/releases/platform-tools')
link('Windows工具ZIP','https://dl.google.com/android/repository/platform-tools-latest-windows.zip')
p('下载并解压，确认 platform-tools 文件夹中有 adb.exe、AdbWinApi.dll 和 AdbWinUsbApi.dll。为兼容项目的一键脚本，建议放在下列位置；也可以放到其他目录，但需要同步修改脚本路径。')
code(r'%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe')
p('ADB是电脑上的工具；USB驱动是Windows识别设备所需的驱动，两者都要准备。无需为使用ADB安装整套Android Studio。')
h('2.3 安装Rockchip ADB驱动')
p('本机实查驱动：Android ADB Interface，提供商 Rockchip, Inc.，版本4.0.0.0，硬件ID为 USB\\VID_2207&PID_0006。当前Windows包名oem204.inf只适用于这台电脑，不可照搬到新电脑。')
p('优先使用已从这台电脑导出的已用驱动，位置为项目 downloads\\usb-driver。将项目复制到新电脑后，以管理员身份打开PowerShell：')
code(r'''$Project = "C:\Users\sun\Desktop\myprojects\RK3588"
pnputil /add-driver "$Project\downloads\usb-driver\*.inf" /subdirs /install''')
p('把 $Project 改成新电脑的实际目录。安装后重新插入USB，在设备管理器确认出现 Android ADB Interface 且没有黄色感叹号。也可用“更新驱动程序→浏览我的电脑”选中该目录并勾选包含子文件夹。')
link('另一下载来源：Radxa厂商工具目录','https://dl.radxa.com/tools/windows/')
p('目录提供Rockchip DriverAssitant及ADB驱动包；如使用安装助手，解压后以管理员身份运行DriverInstall.exe，选择Install Driver，再插拔USB。原首次下载压缩包的URL未保留，不能把该备用来源写成当时的实际下载记录。若系统提示不兼容或签名问题，应向厂家获取匹配驱动，不把关闭签名校验作为常规步骤。')

page('3　通过USB进入盒子并建立端口转发')
h('3.1 在电脑PowerShell检查设备')
code(r'''$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb version
& $adb devices -l
$serial = "1f25a7cf58fbe098"
& $adb -s $serial get-state''')
p('本盒子的预期结果是序列号后显示 device。若换了盒子，请用实际序列号替换 $serial。命令中的 & 用于运行带路径的程序，不能省略。')
h('3.2 进入盒子Linux终端')
code('& $adb -s $serial shell')
p('进入后可执行 uname -m、cat /etc/os-release、whoami。当前盒子的ADB shell可获得root权限，修改系统前确认命令；输入 exit 返回电脑PowerShell。')
h('3.3 建立USB转发（以下仍在电脑执行）')
code('''& $adb -s $serial forward tcp:6080 tcp:6080
& $adb -s $serial forward tcp:8090 tcp:8090
& $adb -s $serial forward tcp:8088 tcp:8080
& $adb -s $serial forward tcp:2222 tcp:22
& $adb forward --list''')
table(['电脑访问入口','作用'],[
 ('http://127.0.0.1:6080/vnc.html','noVNC远程桌面'),
 ('http://127.0.0.1:8090/','会议录音、转写、生成纪要'),
 ('http://127.0.0.1:8088/','盒子语言模型聊天页面'),
 ('ssh -p 2222 sinz@127.0.0.1','通过USB登录盒子SSH')],[7.1,9.7])
p('127.0.0.1是当前电脑自身；USB转发把请求送到盒子。同一个网址在其他电脑上不会自动指向这台盒子。USB断开或ADB服务重启后，应重新执行转发。USB本身不等于给盒子共享互联网。')
h('3.4 日常推荐：使用一键脚本')
p('项目根目录双击“一键启动盒子.cmd”，可打开桌面、聊天和会议页面；只使用会议功能时双击“启动会议纪要.cmd”。首次换电脑先核对ADB路径。当前主脚本用LOCALAPPDATA定位ADB，部分旧辅助脚本仍写死原电脑路径，不应直接照搬。')
p('脚本会等待服务就绪。若报错，先检查 adb devices，再检查第8章的端口和服务；不要连续启动旧的原生模型服务与Docker容器。')

page('4　noVNC从哪里来，以及如何安装')
h('4.1 三个组件各做什么')
table(['组件','用途','本盒子版本'],[
 ('x11vnc','共享盒子现有X11桌面，监听本地5900','0.9.16-ok1'),
 ('websockify','把浏览器WebSocket转换为VNC连接','0.10.0+dfsg1-ok1'),
 ('noVNC','浏览器里的VNC客户端网页，提供操作界面','1:1.3.0-ok1')],[2.7,10.2,3.9])
p('连接顺序：电脑浏览器 → USB转发6080 → 盒子websockify:6080 → x11vnc:5900 → 盒子的真实桌面。它不是Windows远程桌面RDP，也不要求盒子自身安装浏览器。')
h('4.2 本项目实际下载方式')
p('已从盒子APT安装日志核实：使用openKylin软件源安装 novnc、python3-websockify、x11vnc，websockify作为依赖一同安装。实际包源为：')
code('http://ppa.build.openkylin.top/kylinsoft/anything2.0/openkylin\n发行版：nile；组件：main；架构：arm64')
p('历史安装时使用过127.0.0.1:18080的临时HTTP代理；该代理不是noVNC必需组件，新人不要照抄不存在的代理参数。历史日志日期受盒子时钟重置影响，不作为真实安装日。')
h('4.3 需要重装时的步骤（盒子Linux，root）')
code('''apt-get update
apt-get install -y novnc python3-websockify x11vnc
command -v x11vnc websockify
test -f /usr/share/novnc/vnc.html && echo NOVNC_FILES_OK''')
p('前提是盒子已联网且APT源可用。若以sinz账号登录，系统管理命令前使用sudo并输入当前sinz密码。不要为了安装这三个包执行整机系统升级。已有盒子日常使用可跳过本节。')
h('4.4 设置VNC访问密码')
code('''install -d -m 700 /etc/rk3588-novnc
x11vnc -storepasswd /etc/rk3588-novnc/passwd
chmod 600 /etc/rk3588-novnc/passwd''')
p('按提示输入并确认VNC密码。它与sinz账号、meeting网页密码不同；已有盒子无需重复设置。服务使用传统VNC密码认证，主要保护USB/本机入口，不要把5900或6080直接开放到公网。')
h('4.5 上游官方网站（介绍及源码）')
link('noVNC','https://novnc.com/info.html')
link('noVNC源码','https://github.com/novnc/noVNC')
link('websockify源码','https://github.com/novnc/websockify')
link('x11vnc源码','https://github.com/LibVNC/x11vnc')

page('5　noVNC服务配置、启动与连接')
p('以下是本盒子现用配置的简化可复现版。以root创建文件，或直接复用项目 deployments/desktop 下的两个.service文件；项目文件包含额外的服务隔离选项。')
h('5.1 /etc/systemd/system/rk3588-x11vnc.service')
code('''[Unit]
Description=RK3588 X11 desktop sharing
After=display-manager.service
Wants=display-manager.service
StartLimitIntervalSec=0
[Service]
Type=simple
ExecStart=/usr/bin/x11vnc -display :0 -auth /var/run/lightdm/root/:0 \\
 -forever -shared -localhost -listen 127.0.0.1 -rfbport 5900 \\
 -rfbauth /etc/rk3588-novnc/passwd -noxdamage -nolookup
Restart=always
RestartSec=3
[Install]
WantedBy=graphical.target''')
p('本机使用X11显示器:0和LightDM授权文件。其他固件若使用Wayland、不同显示器号或其他登录管理器，必须先核对，不能原样复制路径。')
h('5.2 /etc/systemd/system/rk3588-novnc.service')
code('''[Unit]
Description=RK3588 noVNC browser desktop
After=rk3588-x11vnc.service
Wants=rk3588-x11vnc.service
StartLimitIntervalSec=0
[Service]
ExecStart=/usr/bin/websockify --web=/usr/share/novnc \\
 127.0.0.1:6080 127.0.0.1:5900
Restart=always
RestartSec=3
[Install]
WantedBy=graphical.target''')
h('5.3 启用服务并访问')
code('''systemctl daemon-reload
systemctl enable --now rk3588-x11vnc rk3588-novnc
systemctl is-active rk3588-x11vnc rk3588-novnc''')
p('两个服务均应返回active。随后按第3章在电脑建立6080转发，打开 http://127.0.0.1:6080/vnc.html，点击连接并输入VNC密码。若出现Linux登录界面，再使用sinz和该账号密码登录。noVNC侧边栏可调整缩放或发送特殊按键。')

page('6　联网和每天的使用方法')
h('6.1 网络归属先分清')
p('远程桌面内看到的Wi-Fi列表来自盒子的无线网卡，并不是电脑的Wi-Fi列表。两台设备位置、天线和频段支持不同，扫描结果可能不同。电脑联网也不会自动让USB连接的盒子联网。')
h('6.2 通过命令连接Wi-Fi（盒子Linux，root）')
code('''nmcli radio wifi on
nmcli device status
nmcli device wifi list --rescan yes
nmcli --ask device wifi connect "你的Wi-Fi名称" ifname wlan0
nmcli connection modify "你的Wi-Fi名称" connection.autoconnect yes
nmcli -f GENERAL.STATE,IP4.ADDRESS device show wlan0
ip route''')
p('使用 --ask 按提示输入密码，避免把密码写进命令历史。连接成功应显示connected、有IP地址并有default默认路由。保存过的网络可执行以下命令：')
code('nmcli connection up "oppo find x8"')
p('如果连接配置名称与SSID不同，先运行 nmcli connection show，后续操作使用实际配置名称。更换Wi-Fi需要首次连接并保存；以后只要热点/路由器可用即可自动连接。')
h('6.3 当前热点问题的交接状态')
p('2026年11月21日，oppo find x8可被扫描到，但多次出现Authentication timed out；重新保存密码、重启手机热点及盒子Wi-Fi组件后仍未确认连通。尚不能确定是密码、信号、热点限制或兼容性中的哪一项。需要继续检查手机热点黑名单、接入上限、距离，并用另一个已知可用网络交叉验证。')
h('6.4 每日开机流程')
bullets(['插电开机，确保保存的Wi-Fi或网线可用；模型及桌面会自动启动。','现场使用：插入USB，执行一键启动脚本；USB模式下可使用桌面和本地会议页面，即使公网暂时不可用。','远程使用：先确认盒子上网，再访问公网会议页面或SSH；电脑无需与盒子处在同一Wi-Fi。','录音前测试麦克风，录音过程中不要关闭网页；结束后等待转写，再生成纪要。','需要断电时先结束录音与总结，保存结果，再通过盒子终端执行 sudo poweroff。'])
h('6.5 快速判断是否真的可用')
code('''systemctl is-active docker rk3588-public-tunnel
docker ps --format '{{.Names}} {{.Status}}'
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8090/health''')
p('本地两个health返回ready，只能说明模型/语音已就绪。公网隧道仍可能因断网不断重试；还必须从外部访问网页或SSH验证。')

page('7　会议服务、模型接口及公网SSH')
h('7.1 常用访问入口')
table(['入口','使用方式'],[
 ('本地会议网页','http://127.0.0.1:8090/；需要电脑建立USB转发'),
 ('公网会议网页','https://47.104.9.105/；用户名meeting，密码单独交接'),
 ('OpenAI Base URL','https://47.104.9.105/v1；使用独立API Key'),
 ('模型名称','文字：qwen3.5-2b；语音：sensevoice-small'),
 ('公网SSH','ssh rkbox@47.104.9.105；默认22端口，输入指定密码')],[4.3,12.5])
p('公网SSH登录后会自动进入盒子sinz终端，hostname应为sinz01。rkbox只是服务器上的转接账号，不是盒子的本地用户名。服务器root账号和普通使用者无关，无需交接给一般同事。')
h('7.2 公网连接的原理')
p('盒子主动通过SSH连接云服务器，建立反向隧道。网页/API由服务器HTTPS转发；SSH通过服务器22端口的专用账号进入盒子。盒子无需公网IP或路由器端口转发；换网络后只要能访问服务器22端口，隧道就会自动重连。')
p('服务器内部22222端口仅监听127.0.0.1，不需要在安全组开放22222。noVNC目前主要通过USB访问，不能把公网meeting网址当作远程桌面入口。')
h('7.3 账号和凭据不要混用')
table(['凭据','用途／交接方式'],[
 ('sinz密码','盒子本地登录、USB SSH与sudo；曾修改过，不使用初始123456'),
 ('VNC密码','noVNC连接时的第一层密码，独立于sinz密码'),
 ('meeting网页密码','公网网页Basic认证；项目.secrets/public-access.json'),
 ('API Key','Bearer认证；项目.secrets/api_key或openai-access.json'),
 ('rkbox密码','任意电脑经公网22端口进入盒子；由负责人单独交接')],[4.2,12.6])
h('7.4 模型使用边界')
bullets(['当前模型上下文2048 token；长会议使用网页分段总结，接口调用需自行分段。','网页导入支持浏览器可解码音频，上限100MB/60分钟；独立ASR接口为25MiB/10分钟。','当前不做说话人识别，不保证人名、日期及归纳完全正确；结果必须核对。','公网音频经过服务器转发，推理在盒子内完成；不是音频从未离开局域网。'])
p('现有Docker容器名为rk3588-meeting，包含模型和语音服务。旧的rk3588-qwen35、rk3588-meeting原生systemd服务已停用，不要同时启动两套模型。详细调用格式见“同事访问与API调用说明.md”。')

page('8　常见问题：USB与远程桌面')
h('8.1 adb devices没有设备／设备离线')
p('先检查供电、数据线和USB Device/OTG接口；再看设备管理器是否识别为Android ADB Interface。若出现未知设备或黄色感叹号，按第2章重新安装匹配驱动。')
code('''& $adb kill-server
& $adb start-server
& $adb devices -l''')
p('重启ADB会影响其他ADB设备的会话，操作前确认。显示unauthorized时检查设备是否有授权提示；Linux固件的授权方式由厂家决定，不应随意删除设备密钥。显示多个设备时，所有命令都加 -s $serial。')
h('8.2 页面打不开／USB转发消失')
code('''& $adb -s $serial forward tcp:6080 tcp:6080
& $adb forward --list''')
p('确认浏览器输入的是http而非https，网址为127.0.0.1:6080/vnc.html。检查USB仍连接；若本机6080被占用，可改用 forward tcp:6081 tcp:6080，然后访问127.0.0.1:6081/vnc.html。')
h('8.3 noVNC能打开，但无法连桌面或出现黑屏')
p('先在盒子终端查看服务和日志，区分“网页服务故障”与“桌面会话故障”：')
code('''systemctl status rk3588-x11vnc rk3588-novnc --no-pager
journalctl -b -u rk3588-x11vnc -u rk3588-novnc -n 60 --no-pager
ls -l /var/run/lightdm/root/:0
systemctl status display-manager --no-pager''')
p('日志若提示打不开显示器或授权文件，应核对实际X11会话、LightDM路径及显示器号；不要靠重装noVNC碰运气。密码错误时区分VNC密码与Linux登录密码。确认配置后可重启两个桌面服务，当前远程桌面连接会中断再恢复：')
code('systemctl restart rk3588-x11vnc rk3588-novnc')
h('8.4 右下角无Wi-Fi图标／网络图标点不开')
p('项目曾补充nm-applet启动项，尝试把 nm-applet --indicator 改为 nm-applet 并重启托盘程序；用户反馈仍无法点击，因此不能视为根治。当前可靠替代方案是第6章的nmcli。不要因为托盘不可点击就判断网卡不存在。')
h('8.5 开始菜单打不开／桌面界面异常')
p('历史记录中出现过该问题，但没有足够证据确认最终修复。先用ADB或SSH执行必要操作，避免被图形界面阻塞。需要注销或重启桌面时，应先结束会议并保存工作；不要把重启显示管理器作为无影响操作。')

page('9　常见问题：联网、公网与模型')
h('9.1 模型已启动，但网页返回502或SSH连接失败')
p('2026年11月21日实查：Docker和本地两个health正常，而wlan0断开、没有默认路由，服务器反向端口不存在；公网返回502，SSH转接报Connection refused。原因是网络未通，并非模型没有自启。先修复网络，再等待隧道重连：')
code('''nmcli device status
ip route
journalctl -b -u rk3588-public-tunnel -n 30 --no-pager''')
p('若Network is unreachable，先联网。网络恢复后如隧道仍异常，再执行 systemctl restart rk3588-public-tunnel。公司或校园网络若限制服务器22端口，也可能造成隧道失败。')
h('9.2 Wi-Fi认证超时')
p('已执行：重新保存已知密码并启用自动连接、重启热点、重启盒子Wi-Fi组件；本次仍未成功。日志关联到热点后出现Authentication timed out，未获得IP。认证超时不能单独证明密码错误。检查信号、热点黑名单/接入上限，再尝试其他可用网络；若必须重启网络服务，会中断当前网络会话，优先保留USB管理入口。')
h('9.3 Docker启动失败：nft不受支持（已解决）')
p('本机曾出现 iptables: Failed to initialize nft: Protocol not supported。确认内核支持传统iptables后，切换后端恢复Docker：')
code('''update-alternatives --set iptables /usr/sbin/iptables-legacy
update-alternatives --set ip6tables /usr/sbin/ip6tables-legacy
systemctl restart docker
docker info''')
p('这是针对本机内核的修复，不应在其他机器上无条件执行；重启Docker会影响容器。')
h('9.4 PowerShell调用接口返回400（处理方式）')
p('PowerShell 5.1把JSON直接传给curl.exe时可能损坏双引号。改用Invoke-RestMethod并将JSON转换为UTF-8字节，或者把JSON写为UTF-8无BOM文件再用curl.exe --data-binary @文件。协议仍为OpenAI Chat Completions。401检查API Key；429稍后重试；不要用网页密码代替API Key。')
h('9.5 时间变成2025年、存储不足或没有浏览器')
p('盒子曾在重启后时钟回到2025年，联网后NTP可校时。用 timedatectl status 检查，必要时执行 timedatectl set-ntp true；未联网前日志时间可能不可信。')
p('2026年11月21日检查过磁盘：58GB文件系统，可用约8GB；只是当时快照，实时值用 df -h / 查看。盒子release目录有约3.5GB已校验备份到电脑的部署包，可在负责人确认后删除重复包，但不能删除模型或会议data目录。盒子未发现已安装浏览器，电脑浏览器即可访问noVNC，无需在盒子安装浏览器。')

page('10　新人交接验收与资料来源')
h('10.1 现场验收清单')
table(['检查项','通过标准'],[
 ('USB与驱动','设备管理器无异常；adb devices显示device'),
 ('远程桌面','完成6080转发；noVNC能看到并操作盒子桌面'),
 ('网络','wlan0已连接、有IP和默认路由；不能只看托盘图标'),
 ('本地模型','8080与8090的health返回ready；简短问题能生成文字'),
 ('会议流程','电脑录音→转写→纪要正常；核对人名和待办'),
 ('公网访问','异网访问meeting和API成功；ssh rkbox@47.104.9.105进入sinz01'),
 ('自动启动','无活动会议时安排重启，再验证上述服务；联网是前提'),
 ('资料与凭据','领取本教程、项目目录、数据备份位置及分别交接的密码/Key')],[3.1,13.7])
h('10.2 必须保留的文件')
p('项目 docs 保存说明，scripts/windows 保存USB启动脚本，deployments/desktop 保存桌面配置，downloads/usb-driver 保存导出的Windows驱动。releases包含离线镜像和模型包，约3.46GiB，安装目标建议至少12GB空闲；其他盒子还需兼容RK3588 ARM64 Linux和NPU驱动，尚未在第二台硬件实测。')
p('盒子 /home/sinz/meeting-app/data 保存会议文字与纪要。/home/sinz/rkllm-qwen35/models 和 /home/sinz/meeting-app/models 保存模型。迁移或清理前先备份；模型只读挂载，历史会议不在分发镜像中。不要把.secrets、SSH私钥或会议记录混进公开部署包。')
h('10.3 本文事实核查依据')
bullets(['Windows当前驱动属性与oem204.inf：Rockchip 4.0.0.0；本次已用pnputil导出已用驱动。','盒子/etc/os-release、APT安装历史与apt-cache policy：确认系统、三个桌面组件版本及软件源。','盒子现用systemd配置，以及项目deployments/desktop、scripts/windows、agent.md。','tests/meeting中的OpenAI接口、网页流程和重启验证记录：2026年11月20日验证通过；不代表当前断网状态已恢复。','2026年11月21日实时检查：模型已启动、Wi-Fi认证超时；图形菜单与网络托盘问题保留未解决标记。'])
h('10.4 后续维护规则')
p('只在出现相应症状时执行修复命令。操作前确认所处的是电脑PowerShell还是盒子Linux，确认是否有会议正在进行。涉及桌面、网络或容器重启时先保存工作；遇到与本教程不同的硬件ID、系统版本或显示会话，先记录实际信息再调整。')
p('本文不包含真实密码。获取最新密码和API Key请联系项目负责人；以最新交接信息为准，不使用聊天记录或旧文档中的初始凭据。')

d.core_properties.title='RK3588盒子使用与维护交接教程'
d.core_properties.subject='Windows USB ADB、noVNC安装配置、联网与故障处理'
d.core_properties.author='RK3588项目组'
d.core_properties.keywords='RK3588,ADB,noVNC,交接,使用教程'
OUT.parent.mkdir(parents=True,exist_ok=True);d.save(OUT)
print(OUT)
