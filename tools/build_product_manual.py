from pathlib import Path
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(r'C:\Users\sun\Desktop\myprojects\RK3588')
OUT=ROOT/'docs/RK3588盒子产品使用说明.docx'
d=Document();section=d.sections[0]
section.page_width=Cm(21);section.page_height=Cm(29.7)
section.top_margin=section.bottom_margin=Cm(2)
section.left_margin=section.right_margin=Cm(2.2)
section.header_distance=section.footer_distance=Cm(.8)

def font(rpr,east='宋体'):
 f=rpr.find(qn('w:rFonts'))
 if f is None:f=OxmlElement('w:rFonts');rpr.insert(0,f)
 for a in list(f.attrib):del f.attrib[a]
 for a,v in [('ascii','Arial'),('hAnsi','Arial'),('eastAsia',east),('cs','Arial')]:f.set(qn('w:'+a),v)
 lang=rpr.find(qn('w:lang'))
 if lang is None:lang=OxmlElement('w:lang');rpr.append(lang)
 lang.set(qn('w:val'),'en-US');lang.set(qn('w:eastAsia'),'zh-CN')
for s in d.styles:
 if s.type in (1,2):
  font(s.element.get_or_add_rPr());s.font.color.rgb=RGBColor(0,0,0);s.font.italic=False
 for border in list(s.element.iter(qn('w:pBdr'))):border.getparent().remove(border)
for name in ['Normal','Body Text','TOC 1','TOC Heading']:
 if name not in d.styles:d.styles.add_style(name,1)
 s=d.styles[name];font(s.element.get_or_add_rPr());s.font.size=Pt(11)
 s.paragraph_format.line_spacing=1.2;s.paragraph_format.space_after=Pt(6)
for name,size in [('Title',22),('Heading 1',16),('Heading 2',12)]:
 s=d.styles[name];font(s.element.get_or_add_rPr(),'黑体');s.font.size=Pt(size)
 s.font.bold=True;s.font.italic=False;s.font.color.rgb=RGBColor(0,0,0)
 s.paragraph_format.space_before=Pt(8);s.paragraph_format.space_after=Pt(6)
s=d.styles.add_style('Code Plain',1);font(s.element.get_or_add_rPr());s.font.size=Pt(9)
s.paragraph_format.line_spacing=1.05;s.paragraph_format.space_after=Pt(0)
# Remove theme-dependent font defaults, including the default run properties.
defaults=d.styles.element.find(qn('w:docDefaults'))
if defaults is not None:
 rd=defaults.find(qn('w:rPrDefault'))
 if rd is not None:
  rp=rd.find(qn('w:rPr'))
  if rp is not None:font(rp)
footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
footer.add_run('第 ');field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field);footer.add_run(' 页')
for r in footer.runs:font(r._element.get_or_add_rPr());r.font.size=Pt(9)

def p(t):return d.add_paragraph(t)
def h(t):return d.add_heading(t,2)
def chapter(t):
 para=d.add_heading(t,1);para.paragraph_format.page_break_before=True
def code(t):
 lines=t.strip('\n').splitlines()
 for i,line in enumerate(lines):
  para=d.add_paragraph(line or ' ','Code Plain');para.paragraph_format.keep_with_next=i<len(lines)-1
  shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'F2F2F2');para._p.get_or_add_pPr().append(shade)
 blank=p('');blank.paragraph_format.space_after=Pt(0);blank.paragraph_format.line_spacing=1
 blank.paragraph_format.space_before=Pt(0);blank.runs
def table(headers,rows,widths):
 t=d.add_table(rows=1,cols=len(headers));t.style='Table Grid';t.autofit=False
 for i,x in enumerate(headers):t.rows[0].cells[i].text=x
 rep=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(rep)
 for row in rows:
  cells=t.add_row().cells
  for i,x in enumerate(row):cells[i].text=x
 for ri,row in enumerate(t.rows):
  row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
  for i,c in enumerate(row.cells):
   c.width=Cm(widths[i])
   for para in c.paragraphs:
    para.paragraph_format.space_after=Pt(4);para.paragraph_format.space_before=Pt(4)
    for r in para.runs:font(r._element.get_or_add_rPr());r.font.size=Pt(10);r.bold=ri==0
 return t
def url(label,address):
 p(label+'：'+address)

title=d.add_paragraph('RK3588 盒子产品使用说明','Title');title.alignment=WD_ALIGN_PARAGRAPH.CENTER
p('目　录').runs[0].bold=True
toc=d.add_paragraph();field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'TOC \\o "1-1" \\h \\z \\u')
toc._p.append(field)
d.add_heading('1　产品概述',1)
p('本盒子采用 RK3588 处理器，运行 Linux 桌面系统。可通过 USB 连接电脑进行管理，也可在电脑浏览器中使用 noVNC 查看和操作盒子桌面。')
table(['项目','说明'],[
 ('处理器与内存','RK3588；本机内存为 8GB'),
 ('系统','SinzOS，基于 openKylin 的 ARM64 Linux 系统'),
 ('USB连接','使用数据线连接盒子的 USB Device / OTG 调试口，通过 ADB 管理'),
 ('远程桌面','x11vnc 共享桌面，websockify 转发连接，noVNC 提供浏览器操作界面'),
 ('网络','支持无线网络和有线网络；实际可用接口以设备标识为准')],[3.3,13.3])
h('使用前准备')
p('准备盒子配套电源、支持数据传输的 USB 线及 Windows 电脑。电脑安装 Edge 或 Chrome 浏览器。USB 接口位置和电源规格以设备标识及厂家资料为准。')
p('首次使用先安装电脑端驱动与 ADB 工具，再连接盒子。已经配置好远程桌面的盒子，可直接按第 3 章中的连接步骤使用，无需重复安装。')
p('本文中的“电脑 PowerShell”和“盒子终端”是两个不同的操作位置，请按各节标注执行。涉及密码时，使用设备管理员提供的当前密码。')

chapter('2　USB驱动安装与连接')
h('2.1 安装ADB工具（电脑端）')
url('官方下载页面','https://developer.android.com/tools/releases/platform-tools')
p('下载适用于 Windows 的 Platform-Tools，解压到 C:\\Tools，使 adb.exe 位于 C:\\Tools\\platform-tools\\adb.exe。ADB 是连接工具，USB 驱动需另行安装。')
h('2.2 安装Rockchip USB驱动（电脑端）')
url('驱动下载目录','https://dl.radxa.com/tools/windows/')
p('下载适用于 Windows 的 Rockchip DriverAssitant，解压后以管理员身份运行 DriverInstall.exe，选择 Install Driver。重新插入 USB，在设备管理器中确认出现 Android ADB Interface，且无黄色感叹号。若厂家提供了指定驱动，优先使用厂家版本。')
p('如已有驱动文件夹，也可在设备管理器中选择“更新驱动程序→浏览我的电脑以查找驱动程序”，选择该文件夹并勾选“包括子文件夹”。')
p('本机识别为 Rockchip Android ADB Interface，硬件 ID 为 USB\\VID_2207&PID_0006。刷机驱动与系统运行时的 ADB 接口用途不同，连接桌面时无需进入刷机模式。')
h('2.3 连接并检查设备（电脑PowerShell）')
p('给盒子供电，等待系统启动；用 USB 数据线连接电脑和盒子的 Device / OTG 接口。打开 PowerShell，执行：')
code(r'''$adb = "C:\Tools\platform-tools\adb.exe"
& $adb devices -l''')
p('正常情况下，设备列表中会显示序列号，状态为 device。下列序列号仅为本盒子示例，使用时替换为实际输出：')
code('''$serial = "1f25a7cf58fbe098"
& $adb -s $serial get-state
& $adb -s $serial shell''')
p('最后一条命令进入盒子 Linux 终端。输入 exit 可退出并返回电脑 PowerShell。后续电脑端命令使用同一窗口中的 $adb 和 $serial；新开窗口时需重新设置。')
p('USB 连接只提供设备管理和端口转发，不会自动把电脑的互联网共享给盒子。')
h('可复制给AI助手的提示词：连接ADB')
p('我已给 RK3588 盒子通电，并用 USB 数据线连接 Windows 电脑。请帮我检查并完成 ADB 连接：找到 adb.exe，缺少时从官方来源下载 Platform-Tools；检查设备识别和 Rockchip ADB 驱动，按需安装匹配驱动；运行 adb devices -l，使用实际序列号连接盒子。若有多个设备，先确认目标设备。请排查连接异常，并通过读取盒子的系统信息验证连接成功。不要刷机或重装系统。若你不能操作电脑，请逐步提供 PowerShell 命令并根据我的输出继续指导。')


chapter('3　noVNC远程桌面的安装与连接')
h('3.1 软件来源')
url('noVNC官网','https://novnc.com/info.html')
url('noVNC源码','https://github.com/novnc/noVNC')
url('websockify源码','https://github.com/novnc/websockify')
url('x11vnc源码','https://github.com/LibVNC/x11vnc')
p('本盒子通过 openKylin 软件源安装上述组件。noVNC 是浏览器中的客户端界面；x11vnc 负责共享盒子桌面；websockify 负责连接转发。电脑不需要安装独立 VNC 客户端，盒子也不需要安装浏览器。')
h('3.2 安装软件（盒子终端）')
p('盒子需先连接可用网络。以 root 执行下列命令；普通用户登录时，在系统管理命令前添加 sudo。已安装的设备可跳过。')
code('''apt-get update
apt-get install -y novnc python3-websockify x11vnc
command -v x11vnc websockify
test -f /usr/share/novnc/vnc.html && echo OK''')
h('3.3 设置远程桌面密码（盒子终端）')
code('''install -d -m 700 /etc/rk3588-novnc
x11vnc -storepasswd /etc/rk3588-novnc/passwd
chmod 600 /etc/rk3588-novnc/passwd''')
p('按提示输入并确认 VNC 密码。VNC 密码与系统账号密码分别设置。完成后按第 4 章配置并启动服务；已经配置好的盒子直接执行下面的连接步骤。')
h('3.4 打开远程桌面（电脑PowerShell）')
code('''& $adb -s $serial forward tcp:6080 tcp:6080
& $adb forward --list''')
p('在电脑浏览器中打开：http://127.0.0.1:6080/vnc.html。点击连接，输入 VNC 密码。如果随后出现 Linux 登录界面，再输入盒子的系统账号和密码。')
p('浏览器中的 127.0.0.1 指当前电脑，USB 转发会把连接送到盒子。USB 断开或 ADB 重启后，应重新建立转发。noVNC 侧边栏可调整画面缩放、全屏及发送特殊按键。')
h('可复制给AI助手的提示词：连接远程桌面')
p('我的 RK3588 盒子已通过 USB 连接 Windows 电脑，系统为 SinzOS / openKylin。请帮我连接 noVNC 远程桌面：先确认 ADB 设备，检查盒子的 x11vnc、websockify、noVNC 及桌面服务；已安装则直接启动，缺少时按系统软件源安装并配置。建立电脑 6080 到盒子 6080 的 USB 转发，打开 http://127.0.0.1:6080/vnc.html，并确认能显示和操作桌面。保留已有密码；需要输入密码时提醒我操作。连接失败请检查服务日志和端口，不要把桌面端口开放到公网。若不能直接操作，请逐步指导我完成。')


chapter('4　远程桌面服务配置')
p('以下配置适用于本盒子的 X11 桌面和 LightDM 登录管理器。以 root 创建对应文件；其他系统须核对显示器号和授权文件路径后再使用。文件中的反斜杠表示命令续行。')
h('4.1 配置桌面共享服务')
p('文件：/etc/systemd/system/rk3588-x11vnc.service')
code('''[Unit]
Description=RK3588 X11 desktop
After=display-manager.service
Wants=display-manager.service
[Service]
ExecStart=/usr/bin/x11vnc -display :0 \\
 -auth /var/run/lightdm/root/:0 -forever -shared \\
 -localhost -listen 127.0.0.1 -rfbport 5900 \\
 -rfbauth /etc/rk3588-novnc/passwd -noxdamage -nolookup
Restart=always
RestartSec=3
[Install]
WantedBy=graphical.target''')
h('4.2 配置网页转发服务')
p('文件：/etc/systemd/system/rk3588-novnc.service')
code('''[Unit]
Description=RK3588 noVNC desktop
After=rk3588-x11vnc.service
Wants=rk3588-x11vnc.service
[Service]
ExecStart=/usr/bin/websockify --web=/usr/share/novnc \\
 127.0.0.1:6080 127.0.0.1:5900
Restart=always
RestartSec=3
[Install]
WantedBy=graphical.target''')
h('4.3 启动并设置开机自启（盒子终端）')
code('''systemctl daemon-reload
systemctl enable --now rk3588-x11vnc rk3588-novnc
systemctl is-active rk3588-x11vnc rk3588-novnc''')
p('两个服务应均显示 active。5900 和 6080 仅监听盒子本机，由 USB 转发访问。不要直接将这两个端口开放到互联网。')

chapter('5　网络连接与日常操作')
h('5.1 连接Wi-Fi')
p('远程桌面中的 Wi-Fi 列表属于盒子，不是电脑。两台设备的天线、位置和频段支持不同，扫描结果可能不同。')
p('如果桌面网络图标能正常使用，选择 Wi-Fi 并输入密码；如果图标缺失或无法点击，可在盒子终端执行：')
code('''nmcli radio wifi on
nmcli device status
nmcli device wifi list --rescan yes
nmcli --ask device wifi connect "Wi-Fi名称" ifname wlan0''')
p('按提示输入密码。若设备的无线接口不叫 wlan0，应以 nmcli device status 的实际结果为准。')
h('5.2 保存连接与检查联网状态')
code('''nmcli connection show
nmcli connection modify "连接名称" connection.autoconnect yes
nmcli -f GENERAL.STATE,IP4.ADDRESS device show wlan0
ip route''')
p('“连接名称”以 nmcli connection show 输出为准，通常与 Wi-Fi 名称相同。连接成功应显示 connected、有 IP 地址及 default 默认路由。连接到路由器不一定代表互联网可用，还需确认该网络本身可以上网。')
p('重新连接已保存的网络：')
code('nmcli connection up "连接名称"')
h('5.3 使用网线')
p('将盒子网口连接到可用路由器或交换机。网络提供自动地址分配时，通常可自动获取 IP；如需固定地址或网络认证，按所在网络的要求配置。用 nmcli device status 和 ip route 检查状态。')
h('5.4 重启与关机')
p('操作前保存文件并结束正在运行的任务。在盒子终端按需执行以下一条命令：')
code('''sudo reboot
sudo poweroff''')
p('重启后等待系统启动，再在电脑重新建立 USB 转发。关机完成后再拔掉电源，避免在文件写入期间直接断电。')

chapter('6　常见问题与处理方法')
table(['问题','检查与处理'],[
 ('电脑找不到盒子','检查供电、USB数据线和Device/OTG接口；查看设备管理器，安装匹配的ADB驱动。仅充电线无法连接。'),
 ('ADB显示多个设备','命令加 -s 指定实际序列号，避免连接到其他设备。'),
 ('ADB显示offline','重新插拔数据线；必要时重启ADB服务，再检查设备列表。'),
 ('ADB显示unauthorized','检查设备上的授权提示，并按厂家系统的授权要求处理。'),
 ('noVNC网页打不开','确认USB仍连接、6080转发已建立；地址使用http://127.0.0.1:6080/vnc.html。'),
 ('网页打开但连不上桌面','检查两个桌面服务及日志；确认X11会话、授权文件路径和VNC密码。'),
 ('画面黑屏或登录失败','确认盒子桌面会话正常；区分VNC密码与系统登录密码，不要反复重装网页组件。'),
 ('网络图标缺失或点不开','使用第5章的nmcli连接网络。重启托盘程序不一定能解决问题，应以实际网络状态为准。'),
 ('Wi-Fi认证超时','核对密码、距离、热点接入上限及黑名单；重开热点后再试，并用其他可用网络交叉验证。'),
 ('开始菜单无法打开','可先通过ADB终端完成操作；保存工作后再尝试重新登录桌面或重启。该操作不保证解决所有桌面故障。')],[4.1,12.5])
h('6.1 重启ADB服务（电脑PowerShell）')
code('''& $adb kill-server
& $adb start-server
& $adb devices -l''')
p('此操作会中断电脑上现有的 ADB 会话，完成后需重新建立端口转发。')
h('6.2 查看桌面日志并重启服务（盒子终端）')
code('''systemctl status rk3588-x11vnc rk3588-novnc --no-pager
journalctl -b -u rk3588-x11vnc -u rk3588-novnc -n 40 --no-pager
systemctl restart rk3588-x11vnc rk3588-novnc''')
p('先查看状态与日志，确认需要后再执行重启。重启桌面服务会断开当前 noVNC 连接，稍后重新连接即可。若提示显示器或授权文件不存在，先核对第4章的路径和桌面环境。')

chapter('7　扩展功能：模型部署')
p('本章介绍配套部署包的安装方法，包含文字生成和语音转文字服务。已部署的盒子先检查运行状态，不要重复安装或同时启动另一套模型进程。以下安装命令在盒子终端中以管理员权限执行。')
h('7.1 环境与模型')
table(['项目','要求或说明'],[
 ('设备环境','RK3588、ARM64 Linux，建议8GB内存；宿主机须有可用NPU驱动和/dev/dri'),
 ('文字模型','Qwen3.5-2B W8A8，使用RKLLM在NPU运行；当前配置上下文2048 token'),
 ('语音模型','SenseVoice Small INT8，使用sherpa-onnx在CPU运行'),
 ('部署方式','Docker镜像与模型文件分开；模型只读挂载，数据单独保存'),
 ('存储空间','离线包约3.46GiB，建议至少12GB可用空间，用于安装包、展开文件和运行环境')],[3.2,13.4])
p('本包在NPU驱动0.9.8、RKLLM 1.3.1环境验证过。Docker不包含宿主机驱动，其他固件必须先验证兼容性；不能直接部署到x86电脑或Android系统。')
url('文字模型来源','https://huggingface.co/t-firefly/qwen3.5-2b-rkllm-rk3588')
url('RKLLM运行库','https://github.com/airockchip/rknn-llm')
h('7.2 准备并安装配套部署包')
p('将配套 releases 文件夹复制到盒子，例如 /home/sinz/model-release。目录中应包含 install.sh、SHA256SUMS、rk3588-meeting-image.tar.gz、rk3588-meeting-models.tar。该脚本安装的是配套服务，不是任意同名模型的通用安装器。')
p('先检查环境。未安装Docker时，按当前系统支持的方式安装Docker Engine；已有Docker可直接检查：')
code('''uname -m
ls /dev/dri
docker info
df -h /''')
p('Docker正常后，在盒子执行：')
code('''cd /home/sinz/model-release
sha256sum -c SHA256SUMS
sudo bash install.sh''')
p('安装器导入镜像、展开模型，生成独立API Key，并创建 rk3588-meeting 容器。默认目录为 /opt/rk3588-meeting，Docker随系统启动，容器使用 unless-stopped 重启策略。已有同名容器时会停止安装，应先核对，不能直接删除数据重装。')

h('7.3 验证模型与接口').paragraph_format.page_break_before=True
code('''docker ps --format '{{.Names}} {{.Status}}'
docker logs --tail 40 rk3588-meeting
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8090/health''')
p('两个health应返回ready。NPU是否正常以运行日志和实际生成结果为准，不能仅凭容器显示running判断。')
table(['参数','内容'],[
 ('局域网Base URL','http://盒子当前IP:8100/v1'),
 ('文字模型名','qwen3.5-2b'),
 ('语音模型名','sensevoice-small'),
 ('新安装的API Key文件','/opt/rk3588-meeting/secrets/api_key'),
 ('现有盒子的API Key文件','/home/sinz/meeting-docker/api_key；不要混淆新安装路径')],[5.4,11.2])
p('在盒子终端测试新安装环境；现有盒子请替换密钥文件路径：')
code('''KEY=$(cat /opt/rk3588-meeting/secrets/api_key)
curl http://127.0.0.1:8100/v1/chat/completions \\
 -H "Authorization: Bearer $KEY" \\
 -H 'Content-Type: application/json' \\
 -d '{"model":"qwen3.5-2b","messages":[{"role":"user","content":"你好"}],"max_tokens":50}' ''')
p('响应中的 choices[0].message.content 是回答。语音接口为 POST /v1/audio/transcriptions，使用 multipart/form-data 上传 file，model填sensevoice-small；单次不超过25MiB、10分钟。')
h('7.4 日常管理')
code('''docker start rk3588-meeting
docker stop rk3588-meeting
docker logs --tail 60 rk3588-meeting''')
p('以上命令按需使用，不要一次全部执行。手动stop后，容器不会自行恢复，需手动start。旧的原生模型服务与容器不能同时占用8080、8090端口。模型、会议data和密钥文件分开保存，升级前备份数据。')
h('可复制给AI助手的提示词：部署模型')
p('请帮我在RK3588盒子上部署Qwen3.5-2B NPU文字模型和SenseVoice语音转写，使用配套Docker离线包。先检查ARM64系统、内存、空间、NPU驱动、Docker及现有服务；已有部署请先核实，不要删除模型、数据或重复加载。校验安装包，使用独立API Key，配置开机自启，提供OpenAI兼容的模型列表、聊天和语音转写接口。最后实际测试文字生成和音频转写，告诉我Base URL、模型名及密钥保存位置。缺少文件或不兼容时先说明原因，不要擅自刷机、升级内核或驱动。')

chapter('8　扩展功能：模型接口与SSH公网访问')
h('8.1 方案与端口')
p('采用SSH反向隧道：盒子主动连接公网服务器，服务器再把外部请求转回盒子。盒子只需能够上网，不需要公网IP，也不依赖USB。以下以Ubuntu服务器和sinz盒子账号为例；SERVER_IP均替换为服务器真实IP，已有服务器先检查端口与配置，避免覆盖其他服务。')
table(['用途','服务器入口／内部端口','盒子端口'],[
 ('模型API','公网HTTPS 443 → 127.0.0.1:18091','127.0.0.1:8100'),
 ('会议网页（可选）','公网HTTPS 443 → 127.0.0.1:18090','127.0.0.1:8090'),
 ('盒子SSH','公网22的rkbox账号 → 127.0.0.1:22222','127.0.0.1:2223')],[3,8.5,5.1])
p('云安全组与服务器防火墙需允许TCP 22、80、443。18090、18091、22222仅在服务器本地监听，不对公网开放。模型API使用Bearer API Key，SSH使用专门账号，不共用网页认证。')
h('8.2 建立受限隧道身份')
p('① 在盒子上以sinz身份生成专用密钥。若文件已存在，先核对用途，不要覆盖：')
code('''mkdir -p ~/.ssh && chmod 700 ~/.ssh
ssh-keygen -t ed25519 -f ~/.ssh/meeting_tunnel -N ''
cat ~/.ssh/meeting_tunnel.pub''')
p('② 服务器以root创建专用账号，并将上一步公钥写入authorized_keys；只复制.pub公钥，不传私钥：')
code('''useradd --system --create-home --home-dir /var/lib/meeting-tunnel \\
 --shell /usr/sbin/nologin meeting-tunnel
install -d -m 700 -o meeting-tunnel -g meeting-tunnel \\
 /var/lib/meeting-tunnel/.ssh''')
p('authorized_keys文件位于该.ssh目录。每个公钥占一整行，在公钥前加以下限制（下列显示换行仅为排版，写入时合成一行）：')
code('''restrict,port-forwarding,permitlisten="127.0.0.1:18090",
permitlisten="127.0.0.1:18091",permitlisten="127.0.0.1:22222" 公钥类型 公钥内容''')
p('设置该文件权限600，属主meeting-tunnel。服务器SSH还须为该账号允许远程转发；下一页给出配置。')

h('8.3 配置服务器SSH与盒子反向隧道').paragraph_format.page_break_before=True
p('服务器文件 /etc/ssh/sshd_config.d/70-rk3588-meeting.conf：')
code('''Match User meeting-tunnel
    AuthenticationMethods publickey
    PasswordAuthentication no
    AllowTcpForwarding remote
    GatewayPorts no
    PermitListen 127.0.0.1:18090 127.0.0.1:18091 127.0.0.1:22222
    PermitTTY no
    AllowAgentForwarding no
    X11Forwarding no
    ForceCommand /usr/sbin/nologin
Match all''')
p('运行 sshd -t 验证配置，通过后再 systemctl reload ssh。保留当前服务器管理连接，避免配置错误导致失联。')
p('在服务器读取 /etc/ssh/ssh_host_ed25519_key.pub，并通过可信管理通道核对指纹。在盒子 /home/sinz/.ssh/meeting_server_known_hosts 中写入“SERVER_IP 公钥类型 公钥内容”。文件归sinz所有；不要用关闭主机密钥校验的方式省略此步骤。')
p('盒子文件 /etc/systemd/system/rk3588-public-tunnel.service：')
code('''[Unit]
Description=RK3588 reverse tunnel
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0
[Service]
User=sinz
ExecStart=/usr/bin/ssh -NT -o BatchMode=yes \\
 -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes \\
 -o UserKnownHostsFile=/home/sinz/.ssh/meeting_server_known_hosts \\
 -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 \\
 -o ServerAliveCountMax=3 -o ConnectTimeout=15 \\
 -i /home/sinz/.ssh/meeting_tunnel \\
 -R 127.0.0.1:18090:127.0.0.1:8090 \\
 -R 127.0.0.1:18091:127.0.0.1:8100 \\
 -R 127.0.0.1:22222:127.0.0.1:2223 meeting-tunnel@SERVER_IP
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target''')
code('''systemctl daemon-reload
systemctl enable --now rk3588-public-tunnel
journalctl -u rk3588-public-tunnel -n 30 --no-pager''')
p('服务器执行 ss -lnt，确认三个内部端口已监听。隧道连上不代表模型或SSH已就绪，还需分别验证。')

h('8.4 发布HTTPS模型接口').paragraph_format.page_break_before=True
p('服务器先安装Nginx并准备可信证书。使用域名时按域名申请证书；仅使用IP时，需要支持IP证书的CA与ACME客户端。现有服务器使用支持 --ip-address 的Certbot和短期IP证书，不能假设系统自带旧版Certbot支持。')
code('''apt-get update
apt-get install -y nginx python3-venv
python3 -m venv /opt/rk3588-certbot
/opt/rk3588-certbot/bin/pip install certbot
mkdir -p /var/www/rk3588-acme''')
p('先建立只监听80的站点，供证书验证使用；把SERVER_IP替换为真实IP，nginx -t通过后重载：')
code('''server {
 listen 80;
 server_name SERVER_IP;
 location /.well-known/acme-challenge/ { root /var/www/rk3588-acme; }
 location / { return 404; }
}''')
p('确认公网80可访问且客户端支持相应参数后申请证书，按提示完成账户注册：')
code('''/opt/rk3588-certbot/bin/certbot certonly --webroot \\
 -w /var/www/rk3588-acme --ip-address SERVER_IP \\
 --preferred-profile shortlived --cert-name rk3588-api''')
p('签发成功后，在已启用的Nginx站点中增加以下HTTPS服务。证书路径应以实际签发结果为准：')
code('''server {
 listen 443 ssl;
 server_name SERVER_IP;
 ssl_certificate /etc/letsencrypt/live/rk3588-api/fullchain.pem;
 ssl_certificate_key /etc/letsencrypt/live/rk3588-api/privkey.pem;
 location /v1/ {
  auth_basic off;
  client_max_body_size 25m;
  proxy_pass http://127.0.0.1:18091;
  proxy_set_header Authorization $http_authorization;
  proxy_buffering off;
  proxy_read_timeout 360s;
  proxy_send_timeout 360s;
 }
 location / { return 404; }
}''')
p('执行 nginx -t && systemctl reload nginx。API Key由盒子8100网关校验；不要将无认证的8080原始模型端口直接发布。短期IP证书必须自动续期：将以下内容保存为服务器 /usr/local/sbin/rk3588-renew-cert，文件由root所有并管理：')
code('''#!/bin/sh
exec /opt/rk3588-certbot/bin/certbot renew --quiet \\
 --deploy-hook 'systemctl reload nginx' ''')
p('用 sudo crontab -e 在root计划任务中追加下列一行，保留原有任务；每6小时检查一次。若系统已有同用途续期定时器，核实后复用，不重复配置。')
code('0 */6 * * * /bin/sh /usr/local/sbin/rk3588-renew-cert')
p('最后执行 /opt/rk3588-certbot/bin/certbot renew --dry-run，确认续期验证通过。')

h('8.5 配置盒子的独立SSH入口').paragraph_format.page_break_before=True
p('在盒子安装openssh-server，确认sinz账号存在且有可用登录Shell。以root创建 /etc/ssh/meeting_sshd_config：')
code('''Port 2223
ListenAddress 127.0.0.1
HostKey /etc/ssh/ssh_host_ed25519_key
PidFile /run/sshd-meeting.pid
AuthorizedKeysFile /etc/ssh/meeting_authorized_keys
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthenticationMethods publickey
PermitRootLogin no
AllowUsers sinz
UsePAM yes
Subsystem sftp internal-sftp''')
p('服务器为自动进入盒子创建rkbox账号并设置用户登录密码，同时为“服务器→盒子”生成另一对密钥。以下命令仅用于新账号，账号或密钥存在时先检查：')
code('''useradd --create-home --shell /bin/bash rkbox
passwd rkbox
install -d -m 700 -o rkbox -g rkbox /home/rkbox/.ssh
runuser -u rkbox -- ssh-keygen -t ed25519 -N '' \\
 -f /home/rkbox/.ssh/box_login
cat /home/rkbox/.ssh/box_login.pub''')
p('把该公钥追加到盒子 /etc/ssh/meeting_authorized_keys，权限644、root所有。读取盒子的 /etc/ssh/ssh_host_ed25519_key.pub，在服务器 /home/rkbox/.ssh/known_hosts 写入“[127.0.0.1]:22222 公钥类型 公钥内容”；核对指纹，文件归rkbox所有，权限600。')
p('盒子创建 /etc/systemd/system/rk3588-public-sshd.service：')
code('''[Unit]
Description=RK3588 tunnel SSH endpoint
After=network.target
[Service]
RuntimeDirectory=sshd
RuntimeDirectoryPreserve=yes
ExecStartPre=/usr/sbin/sshd -t -f /etc/ssh/meeting_sshd_config
ExecStart=/usr/sbin/sshd -D -f /etc/ssh/meeting_sshd_config
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target''')
code('''systemctl daemon-reload
systemctl enable --now rk3588-public-sshd''')
p('此处新装方案的盒子2223仅用密钥认证；用户输入的密码由服务器rkbox账号校验，服务器再使用专用密钥进入盒子。与盒子的原有22端口登录互不替代。')

h('8.6 让外部电脑只通过服务器22端口登录').paragraph_format.page_break_before=True
p('在服务器创建 /usr/local/bin/rkbox-login，内容如下，设为root所有、权限755：')
code('''#!/bin/bash
set -eu
args=(-o BatchMode=yes -o StrictHostKeyChecking=yes
 -o UserKnownHostsFile=/home/rkbox/.ssh/known_hosts
 -o IdentitiesOnly=yes -i /home/rkbox/.ssh/box_login -p 22222)
if [ -n "${SSH_ORIGINAL_COMMAND:-}" ]; then
 exec /usr/bin/ssh "${args[@]}" sinz@127.0.0.1 "$SSH_ORIGINAL_COMMAND"
else
 exec /usr/bin/ssh -tt "${args[@]}" sinz@127.0.0.1
fi''')
p('服务器创建 /etc/ssh/sshd_config.d/72-rkbox-login.conf：')
code('''Match User rkbox
    AuthenticationMethods password
    PasswordAuthentication yes
    KbdInteractiveAuthentication no
    ForceCommand /usr/local/bin/rkbox-login
    AllowTcpForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    MaxAuthTries 3
Match all''')
p('运行 sshd -t，通过后 systemctl reload ssh。外部电脑即可执行以下命令，输入rkbox账号密码，自动进入盒子sinz终端：')
code('ssh rkbox@SERVER_IP')
p('首次连接核对的是服务器主机指纹。登录后运行hostname确认已进入盒子；原服务器root登录保持原用途。本入口用于交互式终端和远程命令，不承诺兼容SFTP或端口转发。')
h('8.7 从外网验证')
p('API Base URL为 https://SERVER_IP/v1，使用第7章生成的API Key。依次验证：无密钥访问/v1/models返回401；正确密钥能列出模型并完成短问题生成；上传短音频可转写；SSH登录后的hostname是盒子。网络断开再恢复后，确认隧道自动重连。')
p('可选会议网页需另外把/代理到18090并设置独立Basic认证，明确禁止/internal/对外访问；容器PUBLIC_ORIGIN应与实际HTTPS地址一致。API的/v1/不能继承网页Basic认证，否则OpenAI客户端无法正常使用。')
h('可复制给AI助手的提示词：公网API与SSH')
p('请用SSH反向隧道把我的RK3588盒子接入公网服务器。先向我确认服务器地址及管理方式，检查盒子已联网、模型8100接口和SSH服务可用。为模型接口配置可信HTTPS，保留Bearer API Key校验；为盒子配置服务器22端口的专用rkbox账号，密码登录后自动进入盒子sinz终端。隧道内部端口只监听127.0.0.1，使用独立密钥、主机指纹校验、开机自启及断线重连。保留服务器原有服务和管理登录，不公开原始模型与桌面端口，不把密码写入文档。最后从外网实际验证API、SSH和自动恢复，并提供连接命令；缺少信息或受安全组阻挡时明确说明。')


# Explicit fonts on every run prevent WPS from resolving heading theme fonts differently.
for para in d.paragraphs:
 east='黑体' if para.style.name in ['Title','Heading 1','Heading 2'] else '宋体'
 for r in para.runs:
  font(r._element.get_or_add_rPr(),east);r.font.italic=False;r.font.color.rgb=RGBColor(0,0,0)
d.core_properties.title='RK3588盒子产品使用说明'
d.core_properties.subject='USB连接、noVNC远程桌面、网络与常见问题'
d.core_properties.author=''
d.core_properties.keywords='RK3588,USB,ADB,noVNC'
OUT.parent.mkdir(parents=True,exist_ok=True);d.save(OUT);print(OUT)
