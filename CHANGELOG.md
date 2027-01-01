# 更新日志

版本号只用来让你知道"自己手里这份是哪一版"。**每次这里出现新版本，都建议在你的每台机器上重跑一遍部署**——增强文件是写在本机的，仓库更新不会自动同步过去（见排障手册第 10 条）。

查自己是哪一版：`cat VERSION`，或跑 `bash scripts/verify.sh` 看末尾的 `[版本]` 行（它会顺便告诉你本机部署的是不是这一版）。

---

## v1.2.8 补充文档 — 2027-01-01（不改版本号，不需要重新部署）

- `docs/account-safety.md` 新增**第六节「5 小时额度撞线是风控复查点」**（两次封号的共同规律、自动化/重试/残留关联/新号四类放大因素、养号期 80%～85% 停手等守则）与**第七节「Claude 能操控哪个浏览器 & 专用浏览器权限收紧」**（Claude in Chrome 扩展与已连接浏览器的对应关系、只在专用 Profile 保留扩展、不开同步、扩展站点权限与已允许网站的收紧建议、便利性取舍）。

## v1.2.8 — 2027-01-01（经验沉淀与全库文档对齐）

**把 2026-12-31 ~ 2027-01-01 排查与换线实战中的全部经验沉淀进公开文档，并修正全库过时描述。** 纯文档与版本号更新，规则模板和脚本逻辑与 `v1.2.7` 完全一致。

- **`docs/account-safety.md` 大幅扩充**：
  - 第二节补齐专用浏览器 Profile 隔离习惯（独立资料、关「使用安全 DNS」、不装改时区/防指纹扩展）及避免跨区 Google OAuth 一键登录；
  - 新增**第四节「注册、订阅付款与身份验证（KYC）避坑」**：暖号节奏、付款与认证期间的「同国兜底」原则（网页启用支付模板或将机场默认节点临时切美国）、手机端拔 SIM 卡 / 开飞行模式连 Wi-Fi + 关定位、iOS 钥匙串残留与苹果内购风控提醒、以及 Persona 手机扫码用 Safari 拍摄技巧；
  - 新增**第五节「静态住宅 IP 验卡标准与换号本地隔离清理」**：`ipinfo.io` + `scamalytics.com` 验卡与避开代理转租子网、确认 SOCKS5 端口、macOS 专用 Chrome Profile 一键 `.app` 启动器、以及「保资产（`projects/`、`vm_bundles/`、MCP）、去身份（`~/.claude.json*`、桌面登录态与钥匙串）」的 700 归档清理边界。
- **`docs/iphone-notes.md` 第 5 节扩充**：补充手机端敏感操作时默认节点切美国、拔 SIM 卡 / 飞行模式连 Wi-Fi、警惕 iOS 钥匙串与内购风控、以及多颗静态 IP 用 `Claude` 策略组 + `ISP-` 前缀平滑切换的做法。
- **`docs/faq.md` 更新**：校正支付规则说明（日常可关、本机付订阅费或进 Billing 时应开启含 UDP 拒绝的模板或临时切美国节点），补充静态 IP 验卡要点及 `--snapshot` 当场归因提示。
- **修正全库过时口径**：
  - `README.md`：`14 个坑` → `15 个坑`，`verify.sh` 示例输出更新为 `v1.2.7+` 双通道格式；
  - `CLAUDE.md`、`docs/windows-setup.md`、`docs/helping-others.md`：探测对照从单点 `api.ipify.org` 统一改为 `www.cloudflare.com/cdn-cgi/trace`，Windows 手册 W10 同步最新规则替换说明，协助者手册补充 SOCKS5 端口与 `scamalytics` 验卡及「先免费试用几天再付款」顺序。

## v1.2.7 — 2027-01-01（补漏：订阅身份验证 Persona 域名及 WebRTC STUN 防漏）

**补上 Anthropic 第三方实名身份验证服务 Persona（`withpersona.com`）的专线导流与按目的地 UDP 拒绝。** Persona 的托管认证页、CDN、SDK 以及活体摄像头 WebRTC 信令/STUN（`inquiry.withpersona.com`、`webrtc-stun.withpersona.com` 等）均在 `withpersona.com` 下。此前模板未纳入该域名，导致认证页默认走机场节点且 WebRTC STUN UDP 可能穿透或失败。

- `templates/3-rules.yaml`：第 0 节新增 `AND,((DOMAIN-SUFFIX,withpersona.com),(NETWORK,UDP)),REJECT`（迫使活体检测 WebRTC 回落 TCP/443 走静态 IP）；第 4 节新增 `DOMAIN-SUFFIX,withpersona.com,Claude`
- `templates/4-merge.yaml`：`sniffer.force-domain` 新增 `+.withpersona.com`
- `scripts/lanecheck.py`：`EXTRA_DOMAINS` 纳入 `withpersona.com`（自动校验首条 UDP 拒绝、首条 TCP 导流与实时连接漏流）
- `scripts/windows/lane-config.ps1`、`docs/iphone-notes.md`、`docs/porting.md` 同步补上 `withpersona.com`
- `scripts/selftest.sh`：同步更新 `[10]`/`[18]` 用例夹具与断言（88 项全过）

## v1.2.6 — 2026-12-31（体检与规则防截胡重要加固，建议每台机器都重新对齐）

**修复 `verify.sh` 端口误报与基线更新死锁，补齐 `lanecheck.py` 首条规则防截胡与最终节点核验。** 2026-12-31 真机复核发现：部分机场节点在 TLS 握手阶段断开 `api.ipify.org`，导致旧版 `verify.sh` 把远端断开误判成「本地代理端口不通」并整段跳过第 4 项出口双验；同时 `lanecheck.py` 只看规则列表里存不存在部分域名，最前面被插 `DIRECT` 规则或删掉 `claude.ai` 主域名规则都不会报错。

- **重写 `verify.sh` 第 4 项（出口双验）与节点识别**：
  - 分阶段诊断并区分「本地端口连接被拒 (`rc=7`) / 代理 `CONNECT` / 远端 `TLS` 握手中断 (`rc=35`) / 超时 / HTTP 状态码 / 非法出口 IP」；
  - 普通流量出口探测改为主用 `www.cloudflare.com/cdn-cgi/trace`（依次回退 `1.1.1.1/cdn-cgi/trace` → `api.ipify.org`），即使普通探测全部失败也继续核验 Claude 出口，不再跳过双验；重试成功后保留前序异常原因；
  - 同时独立核验**本地混合端口（`--proxy`）**与 **TUN 直出（`--noproxy '*'`）**两条路径；
  - 顶部静态节点与服务器地址改为按 `Claude` 组**当前实际选中的最终节点**读取（修掉多静态节点时永远显示第一个备用 `US-Static` 的 bug）；
  - 修复更换静态 IP 后的**基线更新死锁**：带 `--save-baseline` 时，只要新出口满足「合法外网 IP + 国家 US + 与普通流量分离 + 其余检查全绿」即可平滑更新基线；不满足时仍失败关闭、保护原基线不被覆盖。
- **加固 `lanecheck.py` 规则与最终节点检查（第 2、3 项）**：
  - 从「只查部分规则是否存在」升级为模拟**首条实际命中的 UDP / TCP 规则**：最前面被插入 `DIRECT` / 其他组规则截胡、或误删 `anthropic.com` / `claude.ai` / `claudeusercontent.com` / 关键词 / IP 段规则均会明确报红；
  - 新增策略组到**最终底层出口节点**的链路追查（`lanecheck.py proxies`）：核验 `Claude` 最终落点是否为 `socks5` + `udp: false`、前置 `US-Chain`（支持 `Selector` / `Fallback` / `URLTest`）未落到 `DIRECT` 或静态自环、其他策略组（含嵌套组）未间接落到静态节点；
  - 模板③第 0 节补齐 `http-intake.logs.us5.datadoghq.com` 的按目的地 UDP 拒绝；`templates/optional-payment-rules.yaml` 补齐 5 个支付域名的按目的地 UDP 拒绝（启用支付规则但缺 UDP 拒绝时会报红；额外将非 Claude 域名导进 `Claude` 组时会黄色提醒）；
  - 模板④ `sniffer.force-domain` 同步补上 `+.claudemcpcontent.com`。
- **新增出错当场脱敏归因快照（`bash scripts/verify.sh --snapshot`）**：
  - 一次性抓取时间戳、TUN/代理端口的 HTTP 状态码、`Location` 地区跳转、`cf-mitigated` 质询头，以及同一时刻内核活动连接的进程、目标主机、命中规则与策略链，公网 IP 自动打码，方便按真实出错请求归因（详见排障手册第 15 条）。
- **多端与兼容性同步**：
  - `probe.sh` 与 `docs/compatibility.md` 更新 Claude Code `2.1.358` `.app` 包结构（进程名为 `claude`，mihomo `ProcessName` 忽略大小写匹配，不再误报成「版本号 claude」）及 Chrome 159 实测记录；
  - `docs/iphone-notes.md` 将通用按目的地 UDP 拒绝与 `udp-policy-not-supported-behaviour = REJECT` 提至主规则段，验收对照地址改用 Cloudflare `trace`；
  - Windows `lane-config.ps1` / `lane-verify.ps1` 同步最新规则与 Cloudflare `trace` 多源回退，并给普通出口 IP 打码；
  - `selftest.sh` 新增第 19 组（13 项），烟雾测试用例 75 → **88** 项全过。

## v1.2.5 — 2026-12-30（建议每台机器都重新对齐）

**补漏：对照官方域名表和 IP 表，补上模板③缺的地址。** 网页版登录时的人机验证、连接器内容和错误上报原来会走机场节点，和 claude.ai 的静态 IP 对不上。没有证据说明这会导致封号，只是让同一次访问的出口保持一致。

- 新增域名：`hcaptcha.com`、`challenges.cloudflare.com`（人机验证）、`claudemcpcontent.com`（连接器内容）、`browser-intake-us5-datadoghq.com`（错误上报），以及关键词 `claude`；来源 https://code.claude.com/docs/en/network-config
- 新增 IP 段 `153.61.224.0/22`；来源 https://platform.claude.com/docs/en/api/ip-addresses
- 每条导流都在第 0 节配了对应的「UDP → REJECT」
- `lanecheck.py`（`verify.sh` 第 3、5 项）会检查这些地址，缺了或漏了都报红；`selftest.sh` 新增第 18 组，用例 72 → **75**
- Windows 脚本 `scripts/windows/lane-config.ps1` 的规则这次没改

**已部署的机器**：按 `CLAUDE.md`「已部署的机器：升级对齐」补规则，GUI 激活后跑 `verify.sh --save-baseline`。

同一版里还有：


- `verify.sh` 新增 `--redact`：体检报告里的公网 IP 换成 `<PUBLIC_IP_n>` 再输出，方便发给别人或贴进对话。比较和基线仍用原值，退出码不变
- 新增 `scripts/redact_ip.py`，可以单独给日志打码：`python3 -I -S scripts/redact_ip.py --text < example.log`。只认公网 IP，发出去之前仍要自己检查账号密码
- README 去掉「账号零异常封禁」的说法：这套方案只管网络出口，没办法保证账号百分之百不被封

## v1.2.4 — 2026-12-19（装了 Claude Duet 的机器需要对齐）

**修复：Claude Duet（Mac 版）有一部分流量没走静态 IP。** 它的进程名是 `Aibo`，不带 Claude 字样，模板③的进程规则全都匹配不到，`verify.sh` 也不认识它，所以不会报红。实测 `sentry.io` 错误上报和 `fcmtoken.googleapis.com` 推送注册走了机场节点（新加坡）。

- 模板③新增两条，按安装路径 `/Applications/Claude Duet.app/` 匹配：一条拒绝 UDP，一条导流到 Claude 组
- `lanecheck.py`（`verify.sh` 第 3、5 项）认得 Duet 了：没规则、或者它的连接没走 Claude 组都会报红
- `selftest.sh` 新增第 16 组，用例 67 → **70**；旧版脚本跑这组 3 条全失败
- `docs/iphone-notes.md`：补上小火箭里 Duet 要加的规则（手机语音走向尚未实测）
- Clash Verge 2.6.0（mihomo v1.19.35）实测兼容，已记入 `docs/compatibility.md`；这一版不再接受按文件路径热重载，只能走 GUI 激活
- 实机验证（2026-12-19）：GUI 激活后，Duet 的 TCP 连接命中路径规则、走静态 IP；语音通话的 UDP 被拒 1～2 秒后自动改用 TCP/443，同样走静态 IP；`verify.sh --save-baseline` 六项全绿

**已部署的机器**：按 `CLAUDE.md`「已部署的机器：升级对齐」补上这两条，GUI 激活后跑 `verify.sh --save-baseline`。没装 Duet 的机器不受影响。

## v1.2.3 — 2026-11-05（加固，建议每台机器都重新对齐）

**加固：发往 Claude 的 UDP 一律拒绝，不管是哪个程序发的。** 这条专线不支持 UDP（静态节点 `udp: false`），所以发往 Claude 的 UDP 只有两种结局：被拒绝后程序自动改用 TCP，或者被 mihomo 跳过所有规则、从国内 IP 直连（v1.2.2 修的就是后一种事故）。v1.2.2 只按程序名拦了 Chrome 和 Claude 自己，换 Safari / Edge / Arc 打开 claude.ai，或者下次哪个程序再改名，照样会漏。

- 模板③最前面新增**第 0 节**：anthropic.com、claude.ai、claude.com、claudeusercontent.com、含 anthropic 的域名、Anthropic IP 段 160.79.104.0/23，各一条「目的地 + UDP → REJECT」。只针对 Claude 的地址，其他网站的 HTTP/3 不受影响；用起来没有区别（浏览器本来就是 QUIC 和 TCP 同时试，QUIC 不通就用 TCP）。前提是 DNS 用 fake-ip（Clash Verge 默认），UDP 连接才认得出域名，认不出时由 IP 段那条兜底。原来按程序名的拦截保留，作为第二道保险
- `verify.sh` 第 3 项新增核对：这一组规则是否齐全、是否排在所有 Claude 导流规则前面。有了它，Edge / Brave / Arc 在跑也不再黄色提醒
- `verify.sh` 第 5 项（`lanecheck.py conns`）：任何程序发往 Claude 的 UDP 都会被识别为漏流，只有 IP 没有域名的连接也按 Anthropic IP 段认出来
- 修了一处误判：按 IP 段拦 UDP 的规则曾被当成「全局 UDP/443 拦截」报红
- README 的分层规则图、排障手册第 2 条、移植规格等同步更新；`docs/iphone-notes.md` 加了手机上自查 QUIC 漏流的方法
- `selftest.sh` 新增第 15 组（7 项），用例 60 → **67**。旧版判定脚本跑这组 7 条失败 6 条，剩下一条是「没加固时 Edge 在跑要提醒」，用来确认原有行为没被改坏
- 新规则先用本机内核 `verge-mihomo -t`（v1.19.33）离线检查语法，并用故意写错的反例确认这个检查会报错
- 实机验证（2026-11-05，Clash Verge 2.5.10 + mihomo v1.19.33）：GUI 激活后，用一个不是 Chrome 也不是 Claude 的程序向 claude.ai 和 Anthropic IP 各发一个空的 UDP 测试包，分别命中第 0 节的域名规则和 IP 段规则并被 REJECT（`/rules` 命中次数 0 → 1，实时日志对得上）；`verify.sh --save-baseline` 六项全绿

**已部署的机器**：按 `CLAUDE.md`「已部署的机器：升级对齐」把第 0 节补到 rules 文件最前面，GUI 激活后跑 `verify.sh --save-baseline`。

**同版一起发布的改动：**

- **Clash Verge 2.5.9 / 2.5.10（mihomo v1.19.33）实测兼容**（2026-11-05 从 2.5.8 升到 2.5.10）：socket、日志位置和 2.5.8 相同，增强文件和规则原样生效，`verify.sh` 六项全绿。2.5.9 新增的「DNS 模式」选项不设置时不影响 fake-ip。已记入 `docs/compatibility.md`，`probe.sh` 不再对这两个版本报「没有实测记录」
- `verify.sh` 第 4 项：claude.ai 请求**最多试 3 次**，连续失败才报红；重试后才成功的，提示「线路有偶发断连」。起因：2026-11-05 实测静态 IP 线路约 1/8 的请求在 TLS 握手时被断，单次失败就报「出口变了：请求失败」，属于误报。单次超时 25 秒 → 15 秒
- `selftest.sh` 新增第 14 组（用假 curl 模拟偶发失败和持续失败），用例 58 → **60**；旧版 `verify.sh` 跑这组两条都失败

## v1.2.2 — 2026-11-02（重要修复，建议每台机器都重新对齐）

**修复：上游升级让规则和体检一起静默失效。** 2026-11-02 实机排查，起因是 Chrome 网页版 claude.ai 突然跳「App unavailable in region」。同时有三个上游变化，**旧版 `verify.sh` 一个都没发现**：

- **Chrome 156 把联网进程改名为 `Google Chrome Helper (Aperitif)`**。模板③的 QUIC 拦截按精确名 `Google Chrome Helper` 写，对不上，于是 QUIC 漏出去了。静态节点和机场节点都是 `udp: false`，mihomo 遇到不支持 UDP 的节点会跳过规则，全跳过就**不经任何规则直接 DIRECT**。结果是国内 IP 直连 claude.ai，被判为地区不可用。模板③改用 `PROCESS-NAME-REGEX,^Google Chrome`
- **Claude Code 原生安装版在 mihomo 眼里的进程名是版本号**（如 `2.1.316`，每次升级都变）。`claude` / `claude.exe` 两条进程规则都抓不到，访问非 Anthropic 域名的请求和 UDP 会漏到默认节点。模板③新增按安装路径 `/.local/share/claude/versions/` 匹配的导流和 UDP 拦截两条。旧版 `verify.sh` 用 `ps` 看进程名（显示的是 `claude`），所以一直误判为已覆盖
- **Clash Verge 2.5.8 挪了 socket 和日志**：socket 挪到 `/var/run/clash-verge-service/users/<uid>/`（生成配置里写的路径还是错的）；内核日志挪进 root 才能读的目录。旧版 `verify.sh` 写死 `/tmp/verge/...`，前三项崩出 Python traceback；第 5 项因为读不到日志、什么都没查，却照样打勾

**`verify.sh` 改为拿真实状态做判断，不再只查规则文本**
- socket、日志路径由新增的 `scripts/probe.sh` 自动探测，优先读运行中内核的 `-ext-ctl-unix` 启动参数
- 第 1 项：读不到日志时，改查「发往 Anthropic 的路由是否经过 Clash 的 TUN 网卡」
- 第 3 项：拿**此刻在跑的**浏览器和 Claude 进程逐个对规则。进程名的取法与 mihomo 一致，用 `proc_pidpath`，不用 `ps`。会检查 QUIC 拦截是否覆盖、是否排在导流规则前面；Edge / Brave / Arc 在跑却没拦截时黄色提醒
- 第 5 项：新增**实时连接扫描**，不依赖日志。能抓到 `rule` 为空的 DIRECT 连接、没走 Claude 组的 claude 域名连接、漏网的 QUIC。日志读得到时，原来的日志扫描照旧做
- API 不可达时各项干净报红，不再崩 traceback；`rollback.sh` 的提示文字也改用探测到的 socket

**新增**
- `scripts/probe.sh`：环境探测（Verge / mihomo / Chrome / Claude Code 的版本与路径），给出兼容性提示，会检查 mihomo 是否 ≥ v1.18.5
- `scripts/lanecheck.py`：规则覆盖和实时连接漏流的判定逻辑。`verify.sh` 调用它，排障时也能单独用
- `docs/compatibility.md`：**版本兼容记录**。每条都标了实测日期和证据，未实测的单独标注；最后一节写明遇到新版本怎么排查、怎么补记录
- `CLAUDE.md`：Phase 0 第一步先跑 `probe.sh` 并处理兼容性提示；新增「已部署的机器：升级对齐」「遇到没记录的版本」两节；所有写死的路径改成探测
- 排障手册：第 2 条补上「地区不可用」这种症状和 Aperitif 这个原因；新增第 13 条（Verge 2.5.8 路径变化）、第 14 条（Claude Code 版本号进程名）

**测试**
- `selftest.sh` 新增第 10–13 组：规则判定（样本就是本次两个坑的真实进程名）、实时连接扫描（样本是现场抓到的那条漏流连接）、socket 探测优先级、API 不可达时不崩。用例 42 → **58**。另外反向验证过：v1.2.1 的旧 `verify.sh` 和旧模板③在这些用例上确实会失败
- 实机验证（2026-11-03，Clash Verge 2.5.8 + mihomo v1.19.32）：GUI 激活后六项全绿；重载之后新建的 Claude Code 连接全部命中 `ProcessPathRegex`，重载之前就建立的连接仍显示按域名命中
- `verify.sh --save-baseline` 在版本不一致时，不再先报「配置漂移」再写入新版本，改为说明「本次会改记为新版本」

**升级须知**：模板③的新规则需要 mihomo ≥ v1.18.5（`bash scripts/probe.sh` 会检查，Clash Verge 2.x 的近期版本都满足）。已部署的机器按 `CLAUDE.md`「已部署的机器：升级对齐」补规则，然后跑 `verify.sh --save-baseline`。

**此前未发布、随本版一起发布的改动：**

- README 按「先说结论 → 为什么 → 怎么做 → 怎么验 → 红线」重排，249 行压到约 150 行；三段 ASCII 图换成 `docs/assets/` 下三张 SVG（核心链路 / agent 部署流程 / 分层规则匹配）
- 红线收口为**三条**（不装第二个 VPN / 保持规则模式 / 改完 ⌘Q 重启）+ 两条提醒，与 `CLAUDE.md`、`docs/manual-setup.md` 的「三条红线」措辞对齐
- FAQ 与购买渠道拆到 `docs/faq.md`；「分支与路线图」移到本文件末尾
- `docs/iphone-notes.md` 从"步骤未整理"的桩变成完整的 Shadowrocket 配方（2026-08 真机验证）
- 排障手册新增第 11 条（干净 Mac 的 git / python3 依赖）、第 12 条（代理下大文件 HTTP/2 崩流）
- 内部笔记移入 `docs/internal/`（gitignored）；`.gitignore` 补上 `.env`、`.mirror-work/`
- `set-credentials.sh`：密码里的反斜杠不再被当成转义吃掉（`re.sub` 替换串改用 lambda）；`read` 加 `IFS=` 保住密码首尾空格
- `verify.sh`：Verge 2.5.x 的内核日志在 `service-logs/service/`，旧路径读不到导致「TUN 无启动错误」「无漏流」两项**假阴性打勾**；现在先找新路径再回退，都读不到时打黄色警告
- 新增 `scripts/windows/`（体检 / 配置 / 验收 / 诊断四个 PowerShell 脚本）+ 协助者技能 `.claude/skills/remote-setup/`：agent 留在协助者本机、对方 Windows 只开远程终端即可部署，2026-10-05 经网易 UU 远程真机跑通
- 新增 `docs/helping-others.md`（帮人装机流程与消息模板）、`docs/windows-setup.md`（Windows 纯手工图文骨架）；`docs/iphone-notes.md` 补美区 Apple ID 前置
- 新增 `scripts/add-static.rb`（同一台 Mac 加第二个静态 IP，作为 Claude 分组里的备选）：改为**插入文本**写入，不再整份 `YAML.dump` 重写——旧写法会抹掉 `# claude-lane managed` 标记，之后 `set-credentials.sh` 只能报冲突；写入前自证「解析结果 = 旧内容 + 新节点」且注释一行不丢。`selftest.sh` 新增第 9 组（3 种文件形态 + 加完后 set-credentials 仍能替换），用例 31 → **42**

## v1.2.1 — 2026-07-26

**修复 `rollback.sh` 的回滚快照（撤销回滚在 v1.2.0 是坏的）**

- **快照记录的是「回滚前的当前状态」，不再照抄原清单的 kind**：当前文件存在 → 记 `file` 并存副本；当前文件不存在 → 记 `created`。旧逻辑照抄原清单，导致**部署时新建的文件在快照里被记成 `created`**，撤销回滚时不但不恢复、反而又删一次
- **快照目录名改用 `mktemp` 生成唯一后缀**。旧的秒级时间戳在「回滚完立刻撤销回滚」时会和被回滚的目标目录**同名**，于是变成边读 `manifest.tsv` 边往同一个文件追加 → **无限循环卡死**
- 回滚结束时直接打印撤销命令（`bash scripts/rollback.sh <快照id>`）
- 不带 id 时默认回滚**最近一次部署**，不会误选回滚快照；`--list` 把回滚快照单独标注

**测试**
- `selftest.sh` 新增第 7 组：部署前一存在一不存在 → 模拟部署 → 回滚 → **不加任何 sleep 立刻撤销回滚** → 验证被改文件和新建文件都完整恢复 → 再撤销一次验证状态自洽；全部带 20 秒超时守护（macOS 无 `timeout`，脚本内自实现），死循环会被判定失败而不是把测试挂住
- `selftest.sh` 新增第 8 组**静态检查**：扫描所有脚本里 `$VAR` 紧跟非 ASCII 字符的写法（bash 会把标点首字节吃进变量名，`set -u` 下崩溃）。写本次测试时又踩了 6 处，已全部改成 `${VAR}` —— 这类 bug 靠人眼防不住，现在由测试兜底
- 用例数 20 → **31**

## v1.2.0 — 2026-07-26

**版本管理**
- 新增根目录 `VERSION` 作为版本号唯一来源；`verify.sh` 读它写进 `claude-lane-state.json`（此前脚本里写死 `1.1.0`，v1.1.1 发布后就对不上了）
- `verify.sh` 新增 **版本漂移检查**：对比本机部署时记录的模板版本与仓库当前版本，落后就提示重新对齐——把排障手册第 10 条那个"隔两个月忘了哪台刷过"的坑变成自动检测（黄色提示，不计入六项红绿）
- 历史版本补齐 git tag 与 GitHub Release：`v1.0.0` / `v1.0.1` / `v1.1.0` / `v1.1.1` / `v1.2.0`

**新增说明：设备侧地区**
- `docs/account-safety.md` 新增第三节：建议把 macOS **地区设成美国**（界面语言保持中文即可，代价接近零）；**时区不强制改**并说明取舍；提醒别用浏览器时区伪装扩展（会引入更强的指纹信号）
- agent 收尾阶段（Phase 6）自动检查 `AppleLocale` 并提醒；README 增加对应 FAQ

## v1.1.1 — 2026-07-25（修 v1.1.0 的四个真 bug，建议立刻更新）

四个问题都在沙箱里复现过，修完用新增的 `scripts/selftest.sh` 固化成用例（20 项全过）。

- **首次配置凭证会静默退出**：`set-credentials.sh` 在空的 proxies 文件里找不到旧节点名时，`grep` 返回 1，配合 `set -euo pipefail` 直接退出，**全新用户必然踩中**（老用户文件里有旧节点名反而不触发）。已加 `|| true`
- **回滚做到一半崩溃**：`"$SAFETY，"` 这类写法里，bash 会把中文标点的首字节吃进变量名，`set -u` 下报 unbound variable——文件已还原但"接下来要重新激活"的提示没打印。全仓库同类写法共 **5 处**（`rollback.sh` 2、`set-credentials.sh` 2、`verify.sh` 1），已全部改为 `${VAR}`
- **出口基线死锁**：首次没有基线时仍要求"真实出口 == 配置里的服务器地址"，而服务商入口地址常常不等于住宅出口 IP → 报红 → 不写基线 → 永远建不了基线。首次改为只验：出口拿得到、国家是 US、且与普通流量出口不同；普通流量也改为与**真实 Claude 出口**比对（不再与服务器地址比）
- **特殊字符写坏 YAML**：用户名/密码含 `"` 或 `\` 时字符串拼接会生成非法 YAML（实测 `u"ser` / `p"ass\word` 直接写坏配置）。改为一律 `json.dumps()` 转义；写完还会尝试解析校验

**同时改进**
- 一次部署共用 `CLAUDE_LANE_DEPLOY_ID`，凭证写入 / Phase 2 / Phase 3 的改动都进同一个备份点，`rollback.sh <id>` 一次性回滚整次部署
- 备份清单纳入 `profiles.yaml`；**本次新建的文件记为 `created`，回滚时删除**（以前会留下孤儿文件）
- 新增 `scripts/selftest.sh` 烟雾测试；脚本支持 `CLAUDE_LANE_CFG` 覆盖配置路径，测试全程不碰真实配置

## v1.1.0 — 2026-07-25

**安全**
- 新增 `scripts/set-credentials.sh`：静态 IP 的四元组由用户在本地终端隐藏输入、直接写进 Clash 配置，**不再经过 AI 对话**（贴进对话等于发到模型服务端并留在本机会话记录里）。文件权限设为 600；`agent` 只看到打码后的确认信息
- 模板①加入 `# claude-lane managed start/end` 标记，改凭证/升级时只替换标记之间的内容，不碰用户自己加的节点；文件里有用户自有内容且无标记时，脚本拒绝改动并提示走人工合并

**可靠性**
- 新增 `scripts/backup.sh` / `scripts/rollback.sh`：每次部署备份到独立时间戳目录（含清单和 Clash 版本），`rollback.sh` 默认回滚**最近一次**部署。修掉旧文档里"取时间最早的 .bak 回滚"的缺陷——部署过几次之后，最早那份可能是几个月前的状态，会恢复过头。回滚前还会把当前状态另存一份，回滚本身也可后悔
- `verify.sh` 出口校验改为**真实出口基线**：`--save-baseline` 把实测到的出口 IP / 国家写入 `$CFG/claude-lane-state.json`（仅在全绿时写），日常验证与基线比对，能发现"出口悄悄换了"；服务商入口地址不等于最终住宅出口 IP，旧的比对方式可能误判
- `verify.sh` 新增出口国家检查（不是 US 直接报红）

**变更**
- **支付规则默认关闭**：从模板③移出到 `templates/optional-payment-rules.yaml`。副作用是任何网站的 Stripe / Google Pay 付款都会走静态 IP，会稀释"这个 IP 只访问 Anthropic"的画像；且 Claude 订阅**中国大陆发行的卡全部不可用**，多数人加了也没用

## v1.0.1 — 2026-07-25（重要修复，建议每台机器都重新对齐）

**修复：Claude Code 遥测流量漏到默认节点**（实机排查，作者自己的机器就在漏）

- 模板③新增 `DOMAIN-SUFFIX,http-intake.logs.us5.datadoghq.com,Claude`。根因有两层：① macOS 上 mihomo 匹配的进程名是 `ps comm` 看到的小写 `claude`，不是磁盘文件名 `claude.exe`；② **即使补上进程规则也不够**——实测这条连接在 mihomo 的 `/connections` 里 `process` 字段为空（识别不出进程），任何 `PROCESS-NAME` 规则都无从匹配，只能靠域名规则。详见排障手册第 9 条（已重写）
- 模板③进程规则同时覆盖 `claude` 与 `claude.exe`
- `verify.sh` 第 3 项改为核对**当前真实在跑**的 Claude 进程是否都有规则（旧版只查规则存不存在，所以这个漏点一直是绿的）；新增遥测域名规则检查；第 5 项漏流扫描纳入 `datadoghq` / `statsig`

**文档**
- 支付规则补充说明：Claude 订阅**中国大陆发行的卡全部不可用**，需海外信用卡/虚拟卡，因此这组规则对多数人无意义
- 仓库转为公开，措辞相应调整（不再指向"分享人"、不再自称"请勿传播"、不推荐具体服务商）

## v1.0.0 — 2026-07-25

首个可分享版本。

**新增**
- 面向人的完整文档：原理 3 分钟版、`docs/manual-setup.md`（人肉版部署手册）、日常使用、FAQ
- `docs/account-safety.md`：账号安全清单（遥测环境变量的真实语义 + 网页版侧 5 条习惯）
- `docs/porting.md`：非 Clash Verge 客户端的移植规格（未验证）
- Phase -1：没装 Clash Verge 时 agent 帮装并迁移订阅；用别的代理软件的走迁移流程
- README：使用情况说明（约一年、跨 Mac/Windows/iPhone、账号零异常）、平台支持表（区分「方案可用性」与「本仓库自动化」，含 Windows 手动配置要点）、适合谁/不适合谁、静态 IP 具体要求表、agent 流程图、`verify.sh` 示例输出
- `LICENSE`（MIT）、本更新日志

**改进（更少的手工操作）**
- 美国节点不再逐个问用户确认，默认全用
- 增强文件缺失时 agent 尝试自动创建（带备份和失败退回 GUI）
- 重启 Chrome / Claude 桌面版改由 agent 代劳
- `verify.sh` 增加依赖自检（python3 / curl）

**说明**
- 多浏览器：QUIC 拦截规则只覆盖 Google Chrome，Edge / Arc / Brave 需自行照抄替换进程名（模板③注释里有对照表）
- Stripe 规则的副作用（所有网站的 Stripe 付款都会走静态 IP）已在模板里注明

## 更早（2026-04 ~ 2026-07，无版本号阶段）

- 2026-07-24 排障手册第 10 坑：多机配置漂移（模板升级后旧机器需重新对齐）
- 2026-07-13 回滚章节、美国节点关键词扩展、`verify.sh` 端口自动发现
- 2026-07-10 修 Claude Code 的链式代理覆盖（`claude.exe` 进程规则）
- 2026-07-07 重构为 agent 可复刻手册：七阶段流程 + 模板 + `verify.sh` + 排障手册
- 2026-04-14 最初版本：Claude 桌面版强制走静态 IP 的配置笔记

---

## 分支与路线图

- **main = Agent 一键主干**，也是本仓库的长期形态：一条命令装好 Clash，装上 Claude Code 后由 agent 读本仓库、向你要凭证、配好链式代理。macOS 已完整实现；**Windows 的 agent 版是下一个大版本（v1.4）的目标**——架构为「agent 当指挥、脚本当工具」。
- **`codex/bootstrap-v1.3.0`（侧分支，冻结保留，不并入 main）**：脚本/检查点实验版——国内 OSS 固定版分发 + Windows 纯脚本部署路径 + 五机验收发布流水线。经一台 Windows 11 x64 真机验收打磨出 9 项真机修复（已装 Clash 检测、注册表引号、TEMP 异常、脚本块作用域、节点自动扫描、API 编码、TUN 探测等），链式分流已在真机实际跑通。这些经过验证的脚本（六项验证 / 备份回滚 / 证据生成）将在 v1.4 里作为 agent 调用的工具箱回归主干。该分支候选构建冻结于 RC `75f63f0a0fce`，**分支上任何文件改动都会使 RC 归档摘要失效**，故保持只读。
