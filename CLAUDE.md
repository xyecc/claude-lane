# CLAUDE.md — Claude 专线配置执行手册（写给 agent）

你是新机器上的 Claude Code。本手册指导你把「只有 Claude 流量走 美国静态住宅 IP」的 Clash Verge Rev 配置部署到本机。**严格按阶段顺序执行（Phase -1 → Phase 6），每个阶段的 STOP 条件命中就停下来问用户，不要硬闯。**

打扰用户的原则：能自动的自动、能代劳的代劳。整个流程只在三种事上开口——要秘密（四元组、订阅链接）、要 GUI 操作（激活）、STOP 条件命中。其余一律"做完告知"，不要"做前请示"。

通用约定：

- Clash Verge Rev 配置目录：`$HOME/Library/Application Support/io.github.clash-verge-rev.clash-verge-rev`（下文记作 `$CFG`）
- **路径和进程名会随上游版本变，一律探测，不要写死、不要凭记忆**（已知差异全在 `docs/compatibility.md`）：
  - Mihomo 控制 API：先 `SOCK=$(bash scripts/probe.sh --sock)`，再 `curl --unix-socket "$SOCK" http://localhost/<endpoint>`。Verge 2.5.8 的 socket 在 `/var/run/clash-verge-service/users/<uid>/`，老版本在 `/tmp/verge/`，而且生成配置里写的路径不可信
  - 内核日志：`bash scripts/probe.sh` 会告诉你读不读得到。2.5.8 起写在 root 目录，**读不到是正常的**，用 API 的 `/connections` 代替看日志
  - 进程名：以 mihomo `/connections` 里的 `process` / `processPath` 为准，**不要用 `ps` 看**。Claude Code 在 `ps` 里叫 `claude`，在 mihomo 里叫 `2.1.316`
- **一次部署共用一个 deployment id**：进入 Phase 2 之前先定一个（`date +%Y%m%d-%H%M%S` 的值），**之后每次调用 `backup.sh` 都带上它**，这样整次部署的改动都落进同一个备份点、能被一次性回滚：
  ```bash
  export CLAUDE_LANE_DEPLOY_ID=$(date +%Y%m%d-%H%M%S)   # 本次部署固定用这个
  bash scripts/backup.sh <要改的文件...>                 # 可多次调用，都进同一个目录
  ```
  记得把这个 id 告诉用户（出事就 `bash scripts/rollback.sh <id>`）。让用户跑 `set-credentials.sh` 之前，也要请他在同一个终端先 `export` 这个变量，否则凭证那步会单独生成一个备份点
- **备份清单要覆盖全部会被动到的文件**：四个增强文件 + `$CFG/profiles.yaml`（自动创建增强文件时会改它）。**还不存在的文件也照样传给 `backup.sh`**——它会记成 `created`，回滚时直接删除，不会留下孤儿文件
- **绝不索要、绝不接收用户的静态 IP 凭证**。四元组由用户自己跑 `scripts/set-credentials.sh` 写入本机（隐藏输入），你只会看到打码后的确认信息。凭证绝不进入对话、绝不写进本仓库目录、绝不出现在 git 里

---

## Phase -1：代理软件归一（只在必要时进入）

先探测本机代理软件：`ls /Applications | grep -iE 'clash|surge|shadowrocket|quantumult|sing-box|mihomo|flclash|v2ray|stash|loon'`，加上 `scutil --nc list` 看在跑的 VPN。

- **已装 Clash Verge Rev 且能正常上网** → 本阶段跳过，直接进 Phase 0。
- **用的是别的代理软件**（Surge / ClashX / Mihomo Party / sing-box 系等）：向用户说明本方案只在 Clash Verge Rev 上验证过，走迁移——机场订阅链接是通用的，导入 Verge 即可；原软件必须退出、建议卸载（两个代理抢路由是红线第 1 条）。用户执意不换软件 → 指给他 `docs/porting.md`（未验证的移植规格），本流程到此结束。
- **什么代理软件都没装**：照常走下面的安装。

安装与迁移：

1. 装 Verge：`brew install --cask clash-verge-rev`；没有 Homebrew 就把官方下载页给用户手动装：https://github.com/clash-verge-rev/clash-verge-rev/releases
2. 问用户要**机场订阅链接**（机场官网 / 订单邮件里有），让用户打开 Verge →「订阅」页 → 粘贴链接 → 导入。然后读 `$CFG/profiles.yaml` 确认出现了 `type: remote` 条目。
3. 让用户在 Verge 设置里开 **TUN 模式**、保持**规则模式**；同时退出旧代理软件。
4. 验证基础网络通：`curl -sS --max-time 15 https://www.cloudflare.com/cdn-cgi/trace` 有返回才进 Phase 0（部分 IEPL 节点会重置 `api.ipify.org`，用 Cloudflare trace 更稳）。

STOP 条件：用户不肯退出旧代理软件；用户拿不到订阅链接。

## Phase 0：环境体检（只读，不改任何东西）

依次检查，汇总成一份体检报告给用户看，全部通过才进 Phase 1：

0. **环境探测与版本兼容**：跑 `bash scripts/probe.sh`，把输出原样放进体检报告。逐条处理它的提示：
   - ❌ 找不到 socket / mihomo 低于 v1.18.5 → STOP。前者按 `docs/compatibility.md` 最后一节排查；后者让用户先升级 Clash Verge（模板③用到的正则进程规则要求 ≥ v1.18.5）
   - ⚠️ Clash Verge 版本没有实机验证记录 → 可以继续，但要告诉用户「这个版本没验证过」，并且 Phase 5 必须做到所有项都真的执行了（不能因为读不到、连不上而跳过）。发现新差异，按 `docs/compatibility.md` 最后一节补记录
   - ⚠️ Chrome 有更新待重启 → 记下来，Phase 6 重启 Chrome 后重跑一次 `verify.sh`（进程名可能跟着变）
   - **本机以前已经部署过**（`$CFG/claude-lane-state.json` 存在，或订阅的增强文件里已有 `US-Static`）→ 不走全新部署，转下文「已部署的机器：升级对齐」一节
1. **Clash 在跑**：`pgrep -fl verge-mihomo` 有进程，且 `probe.sh` 找到了能应答的 socket
2. **TUN + 规则模式**：`$CFG/clash-verge.yaml` 里 `tun:` 段 `enable: true`；`mode: rule`
3. **订阅已导入且含美国节点**：API `GET /proxies`，在节点名里搜（不区分大小写）「美国 | US | USA | America | United States | 🇺🇸 | Los Angeles | LA | San Jose | Seattle | Dallas | Phoenix | Ashburn | LAX | SJC」，把找到的美国节点名列出来（Phase 1 要用）。注意 `US` 会误匹配 `AUS`（澳洲）/`RUS`（俄罗斯），人工过一遍剔除。**一个都没搜到时不要直接 STOP**：先把订阅的完整节点名列表贴给用户人工指认（机场命名千奇百怪），用户确认确实没有美国节点才停
4. **排查其他 VPN（红线）**：`scutil --nc list`，除 Tailscale 外任何处于 `(Connected)` 的 VPN（尤其 Shadowrocket）都必须先让用户断开并建议卸载。**STOP：用户不处理就不继续**——这是实测导致整机断网的雷。
5. **当前出口基线**：`curl -sS --max-time 15 https://www.cloudflare.com/cdn-cgi/trace` 记下当前机场出口 IP 与国家（`ip=` / `loc=`），后面对比用
6. **平台与依赖**：`uname` 必须是 `Darwin`（本方案只支持 macOS，Windows/Linux 直接告诉用户不支持、指向 `docs/porting.md`）；`command -v python3 curl` 都要有（`verify.sh` 依赖；python3 缺失见 `docs/troubleshooting.md` 第 11 条——装 python.org 官方 pkg 即可，不必让用户装 1.5 GB 的 Xcode 命令行工具）；用到 brew 安装时先确认 `command -v brew`，没有就给官方下载页让用户手动装，别假设有 Homebrew

STOP 条件：Clash 没装/没跑 → 回 Phase -1 处理；订阅里没有美国节点 → 让用户换含美国节点的套餐。

## Phase 1：收集输入（问用户）

1. **凭证：让用户自己写入，你不要接手。** 原话告诉用户：

   > 请你在终端自己跑一次（在 Claude Code 里可以直接输入下面这行，前面的感叹号会在本会话执行）：
   > `! export CLAUDE_LANE_DEPLOY_ID=<本次部署id> && bash scripts/set-credentials.sh`
   > 它会隐藏输入你的密码、直接写进本机 Clash 配置。**别把四元组贴进对话**——贴进来就等于发到模型服务端并留在本机会话记录里。

   脚本跑完用户会得到一段打码信息（节点名、主机前几位、端口、备份目录），让他贴给你即可。
   - 脚本报「当前订阅还没有 proxies 增强文件」→ 先做 Phase 2 的增强文件创建，再让他重跑
   - 脚本报 `MODE=conflict`（那个文件里有用户自己的节点）→ 由你打开文件按模板①的 managed 标记块手工合并，**但仍然不要问密码**：让用户跑完脚本前先把自有内容备份，或让他手工把凭证填进你写好的骨架
   - 顺带向用户解释一句：从国内直连静态 IP 通常超时/被拒是**正常的**（它一般只接受美国来源），这正是要链式代理的原因，不用测
2. **美国节点不用问**：默认把 Phase 0 找到的全部美国节点放进 US-Chain（延迟低的排前面），告知一句「US-Chain 里放了这 N 个美国节点」即可继续，不要等确认；用户主动提了要求才按要求调整。

## Phase 2：定位增强文件

读 `$CFG/profiles.yaml`：

1. 顶部 `current:` 是激活订阅的 uid
2. 找到该订阅条目的 `option:` 段，记下 `proxies` / `groups` / `rules` / `merge` 四个 uid，对应文件在 `$CFG/profiles/<uid>.yaml`

**如果 option 里缺某个 uid（增强文件还没创建过）**：先尝试自动创建——模仿 GUI 的行为，格式已对照真机 Verge 2.x 的 `profiles.yaml` 核实（2026-07）：

1. 备份账本：`cp "$CFG/profiles.yaml" "$CFG/profiles.yaml.bak-$(date +%m%d%H%M)"`
2. 生成 uid：**类型首字母 + 11 位随机字母数字**（proxies→`p`、groups→`g`、rules→`r`、merge→`m`，如 `p7QFkwh6ExbW`）：
   `python3 -c 'import random,string;print("p"+"".join(random.choices(string.ascii_letters+string.digits,k=11)))'`
3. 直接创建 `$CFG/profiles/<uid>.yaml` 并写入模板内容（不必先建空文件再写）
4. 登记两处：`items:` 列表里**照抄本机已有条目的格式**追加一条 `{uid, type: <类型>, name: null, file: <uid>.yaml, updated: <date +%s>}`；当前订阅条目的 `option:` 段里加 `<类型>: <uid>`
5. **激活后必须验证挂载生效**（Phase 4 之后检查生成的 `clash-verge.yaml` 里出现了我们的静态节点和 Claude 规则）。没生效 → 用备份还原 `profiles.yaml`、删掉自建的 uid 文件，退回 GUI 方式：让用户在「订阅」页右键当前订阅 → 分别点「编辑节点 / 编辑分组 / 编辑规则 / 编辑 Merge」→ 什么都不改直接保存退出（让 GUI 自己生成空文件）→ 重新读 `profiles.yaml` 拿 uid。

## Phase 3：写入配置（模板填空）

**先备份**（带上本次的 deployment id；`profiles.yaml` 也要备，不存在的文件照传）：

```bash
export CLAUDE_LANE_DEPLOY_ID=${CLAUDE_LANE_DEPLOY_ID:-$(date +%Y%m%d-%H%M%S)}
bash scripts/backup.sh "$CFG/profiles.yaml" \
  "$CFG/profiles/<proxies uid>.yaml" "$CFG/profiles/<groups uid>.yaml" \
  "$CFG/profiles/<rules uid>.yaml" "$CFG/profiles/<merge uid>.yaml"
```

然后按 `templates/` 下的模板写入对应 uid 文件（若原文件已有用户自己的增强内容，合并而不是覆盖，冲突处问用户；我们自己写的内容尽量包在 `# claude-lane managed start/end` 之间，方便以后只替换这一段）：

1. `templates/1-proxies.yaml` → proxies 文件：**这个文件由用户跑 `scripts/set-credentials.sh` 写，你不要自己填凭证**。已经跑过就跳过，只核对结果：`grep -c 'US-Static' "$CFG/profiles/<proxies uid>.yaml"`，以及 `type: socks5` / `udp: false` / `dialer-proxy: "US-Chain"` 三项在不在（**一个都不能少**）
2. `templates/2-groups.yaml` → groups 文件：US-Chain 里填 Phase 1 确认的真实美国节点名（**必须和订阅里的名字逐字一致，含 emoji 和空格**）
3. `templates/3-rules.yaml` → rules 文件：整体照抄，**规则顺序不能动**（UDP 拦截必须在最前）。最前面一组按目的地拒绝发往 Claude 的 UDP，不管是哪个程序发的（v1.2.3 起，程序改名也不怕）；后面的进程级拦截覆盖了 Chrome（正则匹配，能扛住 Helper 改名）、Claude 桌面版全家，以及 Claude Code（按名字 `claude` / `claude.exe`，外加按安装路径匹配原生安装版的版本号进程名）。**不要把正则规则改回精确名**，原因见 `docs/compatibility.md`。写入后可以先离线核对一次：`python3 scripts/lanecheck.py rules "$CFG/profiles/<rules uid>.yaml"`（会拿本机在跑的进程逐个对规则）
4. `templates/4-merge.yaml` → merge 文件：sniffer 段照抄（若用户 merge 文件里已有其他顶层配置，保留并追加 sniffer 段）

**不要默认加支付规则**：`templates/optional-payment-rules.yaml` 默认不启用（副作用是任何网站的 Stripe/Google Pay 付款都走静态 IP，且 Claude 订阅本来就不收中国大陆发行的卡）。但如果用户明确打算**在本机浏览器里付 Claude 订阅或进 Billing 页**，需提醒机场默认规则通常会把 `stripe.com` 分到非美节点，询问是否一并启用该模板（**必须同时加上其中的第 0 节按目的地 UDP 拒绝**），或在付款期间把机场默认节点临时切到美国。

## Phase 4：激活

**首选（最稳）**：让用户在 Clash Verge GUI 左侧「订阅」页**点一下当前订阅卡片**（触发重新合并 + 内核加载）。

备选（用户不在 GUI 旁）：`curl -X PUT --unix-socket "$SOCK" "http://localhost/configs?force=true" -H "Content-Type: application/json" -d "{\"path\":\"$CFG/clash-verge.yaml\"}"`——注意热重载**不会**重新合并增强文件，只适用于你直接改过生成文件的场景；正常流程用 GUI 激活。

激活后**必查**（真机部署时踩过的坑）：
- 新规则真的加载了：`curl -s --unix-socket "$SOCK" http://localhost/rules | python3 scripts/lanecheck.py rules -`。如果模板③的正则规则不在里面，说明内核拒绝了这份配置（GUI 会报错）→ 用 `probe.sh` 查 mihomo 版本
- TUN 起来了：`verify.sh` 第 1 项会查「发往 Anthropic 的路由是否经过 TUN 网卡」。日志读得到时也可以直接看 `grep -i "Start TUN listening error" "<probe.sh 给出的日志路径>"`

TUN 没接管路由 / 出现 `add route: ... file exists` → 有别的 VPN 占着路由，转 `docs/troubleshooting.md` 第 1 条处理，**不要重复重启内核硬试**。

## Phase 5：验证

```bash
bash scripts/verify.sh --save-baseline
```

六项全绿才算部署完成。任何一项红 → 按脚本输出的提示对照 `docs/troubleshooting.md`，修完重跑。**禁止在验证不过的情况下宣布完成。**

第 3、5 项拿**此刻真实在跑的进程、真实的连接**做判断，所以跑之前让 Chrome（开着 claude.ai）、Claude 桌面版、Claude Code 都处于运行状态，结果才有代表性。第 5 项提示「此刻没有 Claude 相关连接可查」时，开着 claude.ai 再跑一次。

`--save-baseline` 会把这次实测到的**真实出口 IP** 记进 `$CFG/claude-lane-state.json`（只在全绿时才写）。以后日常体检直接 `bash scripts/verify.sh`，它就跟这个基线比——能发现"出口悄悄换了"，这是只比配置里的服务器地址做不到的。

## Phase 6：客户端收尾

1. **重启客户端由你代劳**（QUIC 会话和连接池有缓存，必须完全退出，关窗口没用）：先 `pgrep` 确认哪些在跑，告知用户一句「要重启 Chrome / Claude 桌面版了，网页里没保存的内容会丢」，然后对在跑的执行：
   ```bash
   osascript -e 'quit app "Google Chrome"'; osascript -e 'quit app "Claude"'
   sleep 3
   open -a "Google Chrome"; open -a "Claude"
   ```
   没在跑的应用不要动。
2. 交代用户：打开 claude.ai → 设置 → 帐户 → **活跃会话**：把归属地不是静态 IP 所在地的旧会话全部撤销，重新登录（这步在网页账户里，你代劳不了）
3. 刷新后检查：当前会话的归属地应该显示静态 IP 的地区（美国住宅 IP 常显示为弗吉尼亚州阿什本等）
4. **检查系统地区并提醒**（一条命令，只读）：
   ```bash
   defaults read -g AppleLocale        # 期望形如 zh-Hans_US / en_US，关键是 _US 结尾
   ```
   地区不是 `US` → 建议用户改成美国：系统设置 → 通用 → 语言与地区 → 地区：美国。**界面语言不用动**（中文完全没问题），地区只影响日期数字格式，代价接近零，能让设备侧和美国出口 IP 保持一致。时区**不强制**改（改了日历提醒全错位），详见 `docs/account-safety.md` 第三节
5. 向用户复述三条红线：不装第二个 VPN、不切全局模式、改完配置必须 ⌘Q 完全退出并重启 Chrome / Claude 桌面版。顺带提醒：订阅自动更新后增强文件仍然生效，但如遇异常先跑 verify.sh

## 回滚（任一阶段失败且当场修不好时）

本次部署改过的文件都在 `scripts/backup.sh` 建的那个独立目录里，一条命令回滚：

```bash
bash scripts/rollback.sh --list          # 先看有哪些备份点（显示各点要还原/删除几个文件）
bash scripts/rollback.sh <deployment id> # 回滚指定那次部署（推荐：用你在 Phase 2 定的 id）
bash scripts/rollback.sh                 # 不给 id 就回滚【最近一次】
```

脚本会列出本次要**还原**哪些文件、**删除**哪些本次新建的文件，等你确认；还原前它会把当前状态也存一份（回滚本身可后悔）。还原完按它的提示让用户在 GUI 点一次订阅卡片重新激活，然后确认两件事：内核正常（`bash scripts/probe.sh --sock` 能输出路径）、正常上网没坏。

⚠️ 别再用「找最早的 .bak 文件复制回去」那套老做法——部署过几次之后，最早那份可能是几个月前的状态，会恢复过头。

回滚完成后，如实告诉用户卡在哪个阶段、日志里的相关报错行，由用户决定重试还是先排障，**不要回滚完立刻自动重试**。

## 已部署的机器：升级对齐（仓库更新后 / 体检报版本漂移 / 突然出问题）

适用于：`verify.sh` 末尾报「配置漂移」，或者以前好好的突然出问题（比如 claude.ai 跳「App unavailable in region」、会话显示日本）。**不要整份重写增强文件**，用户可能在里面加过自己的规则。

1. `bash scripts/probe.sh` + `bash scripts/verify.sh`，先看哪项红。红项先对照 `docs/troubleshooting.md` 定位原因，别急着改
2. 定一个 deployment id 并备份 rules 文件（以及要改的其他增强文件）：`CLAUDE_LANE_DEPLOY_ID=$(date +%Y%m%d-%H%M%S) bash scripts/backup.sh "$CFG/profiles/<rules uid>.yaml"`
3. 对照 `templates/3-rules.yaml`，把本机文件里缺的或过时的规则补进去，用户自己加的规则原样保留。可以先离线核对：`python3 scripts/lanecheck.py rules "$CFG/profiles/<rules uid>.yaml"`
4. 让用户在 GUI 点订阅卡片激活 → `bash scripts/verify.sh --save-baseline`。全绿时会把本机的模板版本更新成当前仓库版本
5. 告诉用户 deployment id；如果漏流期间开过 claude.ai，提醒他去撤销归属地不对的会话

## 遇到 docs/compatibility.md 里没记录的版本 / 现象

照 `docs/compatibility.md` 最后一节做。核心是三点：
- **用实时连接说话，别猜**：`lanecheck.py conns` 加上 `/connections` 原始数据里的 `process` / `processPath` / `rule` / `chains` 字段
- **规则优先写正则或路径，不写精确名**
- **修完把新情况记下来**：兼容记录加一行，必要时同步模板、`lanecheck.py` 的已知进程名、`probe.sh` 的已验证版本，把真实样本加进 `selftest.sh`。下一个拿到仓库的 agent 靠这些记录少走弯路

## 改动了 scripts/ 里的脚本？

先跑烟雾测试再交付：`bash scripts/selftest.sh`（在临时目录造假配置，覆盖全新空文件、特殊字符凭证、重复运行、冲突拒绝、回滚删除新建文件、规则与进程名匹配、socket 探测、API 不可达等场景，不碰真实配置）。v1.1.0 有三个 bug 就是因为只在"老配置 + 简单密码"上测过。

## 完成标准

- `scripts/verify.sh` 六项全绿
- 用户在 claude.ai 会话列表看到当前会话归属地 = 静态 IP 地区
- 用户知道三条红线

把最终状态（静态 IP、走了哪个美国节点、验证结果）汇总成几句话报告给用户，收工。
