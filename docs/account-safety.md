# 账号安全清单（本方案之外，别自己给自己挖坑）

专线只解决"出口 IP 干净稳定"。这页记另外两类容易踩的雷：**本机环境变量**和**网页版侧的习惯**。每条都标注了依据强度——**官方文档**（确定）还是**社区传闻**（存疑，按保守处理）。

---

## 一、环境变量：别乱设遥测开关

**结论：本方案不设置任何遥测相关环境变量，你也不要设。**

### `DISABLE_TELEMETRY=1` 是什么（官方文档）

Claude Code 官方环境变量参考里明确写着：设为 1 会退出遥测；遥测事件**不包含**你的代码、文件路径或 bash 命令；**同时也会禁用「功能标志（feature flag）获取」，因此仍在灰度推出的某些功能可能不可用**。

翻译成人话：设了它，Anthropic 收不到你的延迟/可靠性统计，**顺带你也拿不到新功能**（新出的斜杠命令会莫名其妙用不了）。`DO_NOT_TRACK=1` 等价于它。

隐私敏感的企业环境用它是官方支持的正常配置——**官方文档里没有任何一句说禁用遥测会影响账号信誉或触发风控**。

### 社区传闻：切换遥测状态导致封号（⚠️ 存疑，n=1）

2026-07 有开发者复盘：长期设着 `DISABLE_TELEMETRY=1`，某天 `unset` 掉之后跑了个任务，随即收到账号 Suspended 邮件（邮件措辞是"内部调查发现与你账号关联的可疑信号，违反使用政策"）。他推测是"长期零遥测静默 → 突然开始上报"这种行为骤变触发了风控。

**怎么看这件事**：这是单个案例的时间相关性，不是因果证据，官方也从没这么说过。"可疑信号"类封号在国内用户里更常见的已知诱因是共享/频繁跳变的出口 IP、账号共用、地区限制——这也正是本方案（固定美国住宅 IP）要解决的问题。

**保守做法**（成本几乎为零，照做不亏）：

1. 就别设 `DISABLE_TELEMETRY` / `DO_NOT_TRACK` / `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`，保持默认
2. 万一你以前设过：删掉之后**先歇一会儿再跑重活**，别"刚改完立刻开大任务"
3. 自查三处（都设过才算干净）：

```bash
env | grep -iE 'telemetry|nonessential|do_not_track'          # 当前 shell
python3 -c "import json,os;print(json.load(open(os.path.expanduser('~/.claude/settings.json'))).get('env',{}))"   # 全局设置
grep -inE 'telemetry|nonessential|do_not_track' ~/.zshrc ~/.zprofile ~/.zshenv 2>/dev/null   # shell 启动文件
```

三条都没输出（或输出空 `{}`）= 干净。也可以直接跑 `claude doctor`，它会报告功能标志校验是否被禁用。

---

## 二、网页版（claude.ai）侧的习惯

专线配好之后，网页版这边有几件事仍然靠你自己：

1. **配完必须撤销旧会话**：claude.ai → 设置 → 帐户 → 活跃会话，把归属地不是静态 IP 所在地的会话全部撤销并重新登录。不撤销的话，账号在服务端仍然挂着"来自日本/其他地区"的活跃会话，等于专线白配了一半。
2. **一个专用浏览器 profile 只登一个 Claude 账号**：在 Chrome 右上角头像点「添加新个人资料」，新建独立窗口专门只用来登这一个账号（不登录绑过旧号的 Google 账号开同步、不装改时区 / 防指纹 / 代理扩展、并在 `chrome://settings/security` 里**关掉「使用安全 DNS」**，免得绕过 Clash 自己解析域名）。同一浏览器里来回切多个账号，Cookie/指纹会把它们关联起来——这是"可疑信号"里最常见的一类。
3. **确认浏览器流量真的走了专线**：`verify.sh` 第 3 项会拿此刻在跑的浏览器进程逐个核对 QUIC 拦截规则，第 5 项看实时连接里有没有漏网的 QUIC（开着 claude.ai 跑）。v1.2.3 起模板③最前面按目的地拒绝发往 Claude 的 UDP，用 Safari / Edge / Arc / Brave 也不用再自己补规则。Chrome 升级后会改进程名（2026-11 就因此漏过一次），**Chrome 大版本更新后跑一次 `verify.sh`**。
4. **改完配置一定 ⌘Q 完全退出浏览器再开**（不是关窗口）——QUIC 会话和连接池有缓存，不重启就还在走老链路。
5. **别在公共网络/共享 IP 上登你的 Claude 账号，也尽量别用「Continue with Google」跨区一键登录**：咖啡馆 WiFi、公司出口、机场共享节点都会弄乱画像；同时大多数机场配置把 `accounts.google.com` 分到日本/新加坡等节点，一点 Google 快捷登录就会出现"Google 在日本、claude.ai 在美国"。**推荐用邮箱 + 6 位数字验证码登录**（别在微信或国内邮箱 App 里直接点邮件中的登录链接，避免预抓取）。

---

## 三、设备侧：系统地区设成美国

**建议把 macOS 的「地区」设成美国**：系统设置 → 通用 → 语言与地区 → **地区：美国**。

道理很简单：出口 IP 已经是美国了，设备侧也报美国，两边一致。**地区只影响日期/数字/温度这些格式，界面语言完全不用改**——保持中文没有任何问题（美国有大量中文用户，"中文界面 + 美国 IP"是极常见的合法组合）。代价接近于零，做了不亏。

查当前值：

```bash
defaults read -g AppleLocale        # 期望形如 zh-Hans_US（语言中文 + 地区 US）
defaults read -g AppleLanguages     # 形如 ("zh-Hans-US", "en-US")
```

**时区要不要一起改？不强制，看你的实际情况。** 时区是设备侧唯一会"明显对不上"的项——网页能读到你的时区是 `Asia/Shanghai`，而 IP 在美国。

```bash
ls -l /etc/localtime | sed 's|.*/zoneinfo/||'   # 看当前时区
```

- **主要用 Claude、不依赖本机日历提醒的** → 改成美东（如 `America/New_York`）更一致
- **人在国内、日程全按北京时间的** → 别改。改了之后日历、提醒、会议时间全部错位，日常代价很实在；而且"美国 IP + 中国时区"本来就是你的真实处境，并不反常

⚠️ **别为这个装浏览器时区伪装扩展**：扩展本身会给 claude.ai 增加新的指纹特征，还可能被识别成自动化工具——为了消除一个弱信号引入一个更强的信号，方向反了。

> 说明：以上属于"一致性卫生"，**Anthropic 没有任何官方说法**表示它看这些。真正已知有效的仍然是固定干净的出口 IP + 会话卫生。地区设置便宜就顺手做，时区代价大就按需。

## 四、注册、订阅付款与身份验证（KYC）避坑（2027-01 实战沉淀）

1. **同出口闭环与"暖号"节奏**：
   注册、绑卡付款、日常使用都必须在专线六项全绿之后进行。无论是新注册账号还是刚切到新静态 IP 的存量账号，都建议**先用免费版（Free）在该固定出口下正常对话几天**，避免"刚注册 / 刚换异地 IP 几分钟内立刻发起付费交易"命中异常交易风控（触发 Persona 实名审核）。

2. **付款与认证期间的「同国兜底」原则**：
   - **电脑网页端付款（首选）**：若在本机网页绑定海外卡走 Stripe 付款，应启用 [`templates/optional-payment-rules.yaml`](../templates/optional-payment-rules.yaml)（**必须包含第 0 节的按目的地 UDP 拒绝**），确保 `claude.ai`、`stripe.com` 账单/核验门户、人机验证及 `withpersona.com`（Persona 身份验证与活体 WebRTC）全部走同一静态 IP。
   - **机场默认节点临时切同国（美国）**：如果某个环节无法全部走静态 ISP（尤其是手机端无进程分流，或网页加载了未纳入规则的第三方辅助资源时），**在注册、支付、认证期间把机场的默认兜底节点也临时切到与静态 IP 相同的国家（美国节点）**，消除"主请求在美国、外围辅助请求在日本/新加坡"的跨洲分裂。

3. **手机端与苹果内购（iOS IAP）的特殊雷区**：
   - **减少手机端物理地区信号**：确需在手机上执行支付或认证时，建议**拔出国内 SIM 卡（或开启飞行模式仅连 Wi-Fi）并关闭定位权限**，避免原生 App 读取国内运营商代码（MCC/MNC `460`）。
   - **一机一号 / 一 Apple ID 一号，警惕 iOS 钥匙串残留**：iOS 系统底层钥匙串（Keychain）中的应用设备标识**不会随卸载重装 App 或切换 App Store 账号而清除**（除非整机恢复出厂）。**曾封过号的 iPhone 不要再安装原生 Claude App 或通过苹果内购给新号付款**；尽量保持一机一号、一个美区 Apple ID 只付一个 Claude 账号（刚注册零消费记录的全新美区 Apple ID 首单秒充内购也极易触发 Persona 核验）。
   - **手机拍照认证只用 Safari 扫码**：若电脑网页端触发 Persona（`inquiry.withpersona.com`）需调用手机摄像头，在电脑页选择「换手机继续 / 扫码」，直接用 **iPhone 系统相机扫码在 Safari 网页中完成**（先确保手机小火箭已配齐 `withpersona.com` 导流与 UDP 拒绝），不要为此重装原生 App。

---

## 五、静态住宅 IP 到手"验卡"标准与换号时的本地隔离清理

1. **静态 IP 先验卡、再登号**：
   - **看底层运营商（ASN / Org）**：用 `ipinfo.io` 查询，优先选美国本土主流宽带运营商直属网段（如 `AT&T`、`Verizon`、`Spectrum / Charter`、`Frontier`、`Cox` 等），避开借挂在大运营商名下的商业代理转租子网（ISP/Org 出现 `Mauswerks`、`AviationAI`、`Datacamp`、`Cogent`、`M247` 等代理批发机构名）。
   - **看欺诈分与黑名单**：用 `scamalytics.com` 核验，`Server / VPN / Tor / Proxy` 及公开黑名单（Spamhaus、IP2ProxyLite 等）应全为 `No`，欺诈分（Fraud Score）越低越好（优选 `Low` 档 `< 25`）。刚购买 24 小时内若抽到高分或转租段，可联系服务商客服尝试免费更换；复制四元组时务必确认选的是 **SOCKS5 端口号**（部分面板商 HTTP 与 SOCKS5 端口不同）。
   - **专号专卡**：曾绑定过被封禁账号的旧静态 IP，开新号时建议更换，避免 IP 历史关联。

2. **独立浏览器启动器与换号「保资产、去身份」清理**：
   - **专用浏览器一键入口（macOS）**：在 Chrome 新建独立个人资料（如 `Profile 3`）后，可用一行命令封装成 `.app` 拖到程序坞，避免和日常浏览器串窗口：
     ```bash
     /usr/bin/open -na "Google Chrome" --args --profile-directory="Profile 3" "https://claude.ai"
     ```
   - **换号只清身份、不删对话心血**：需要启用新账号时，**严禁整目录 `rm -rf` 删除 `~/.claude` 或 `~/Library/Application Support/Claude`**。正确做法是先做权限 `700` 的本地归档备份，再只移走旧身份与设备文件：
     - **CLI**：`~/.claude.json*`（含 `oauthAccount` / `machineID`）、`~/.claude/backups/`
     - **桌面版**：`Cookies`、`Local Storage`、`Session Storage`、`IndexedDB` 及含 `ant-did` / `account` 的顶层状态文件（**保留 `claude_desktop_config.json` 与 `vm_bundles/`**）
     - **钥匙串**：仅按精确服务名删除 `Claude Safe Storage` 和 `Claude Code-credentials*`
     - **完整保留**：`~/.claude/projects/`（历史对话不绑定账号）、`file-history/`、`skills/`、`plugins/`。切记**等新静态 IP 配好并通过 `verify.sh --save-baseline` 全绿之后**，再首次启动桌面版或专用浏览器登录新号。

---

## 六、一句话总结

**能拿到官方依据的**：遥测开关是正常配置项，但 `DISABLE_TELEMETRY` 会连带关掉新功能获取，所以没必要设。
**没有官方依据、只是保守起见**：不要在"长期关闭"和"开启"之间来回切，尤其别切完立刻跑重活。
**真正已知会招风控的**：出口 IP 乱跳、多账号混用、共享网络——这才是本方案存在的理由。
