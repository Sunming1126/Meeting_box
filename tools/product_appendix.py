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
