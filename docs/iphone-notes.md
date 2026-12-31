# iPhone（iOS）配法：Shadowrocket 小火箭

**能做到。** iOS 上用 **Shadowrocket（小火箭）** 可以配出和 Mac 等价的效果——只有 Claude 相关流量走美国静态住宅 IP，其余走机场。作者本人的 iPhone 就是这么配的，长期在用；下面的配方来自 2026-08 一次真机部署，**已验证可用**。

手机上没有 agent，全部在 App 界面里点，配置本身 5 分钟。目标状态和 Mac 一致（见 [`porting.md`](porting.md)），只是 iOS 没有进程级分流，只能做域名 + IP 两层。

**真正花时间的是第 0 节**——小火箭不在国区 App Store，要先有美区 Apple ID 和礼品卡。这一步该由机主**提前几天自己做**，不要留到协助当天。

> 📷 截图待填：第 0 节 `I01`–`I06`，第 2–4 节 `I07`–`I12`，另录一段 60 秒 iOS 录屏 `iphone-config.mp4` 走完第 2–3 节。放 `docs/assets/iphone/`，脱敏后替换 📷 行。

## 0. 装小火箭之前：美区 Apple ID + 礼品卡 + 购买（⚠️ 骨架，细节待真机补）

1. **准备一个没绑过 Apple ID 的邮箱**（新注册的 Gmail / Outlook 都行）。
2. **只切 App Store 账号，不动 iCloud**：设置 → App Store → 点顶部当前账号 → 退出登录（⚠️ 这里只是退出商店账号，照片 / 备份的 iCloud 账号保持不动）。📷 I01
3. **注册美区 Apple ID**：用上面的邮箱新建，国家 / 地区选 **United States**；付款方式选 **None**（⚠️ 若不出现 None，先登录 App Store 再走一遍「检查」）；账单地址填一个美国地址（免税州如 Oregon 更省事）；手机号 ⚠️ 待确认国内号码能否收验证码。📷 I02 · 📷 I03
4. **买美区礼品卡并充值**：【你常用的购买渠道】买一张 **$5–10 的 US App Store & iTunes 礼品卡**（小火箭 $2.99），App Store → 顶部头像 →「兑换礼品卡或代码」→ 输入卡号。📷 I04
5. **购买 Shadowrocket**：App Store（此时是美区）搜 `Shadowrocket` → $2.99 → 购买。📷 I05
6. 装好后**可以把 App Store 切回国区账号**，小火箭留在手机上照常用；以后它要更新再切回美区。📷 I06

> 常见坑：在**已有的国区 Apple ID 上改地区**——会牵扯余额 / 订阅 / 家庭共享，别这么干，另开一个美区账号最干净。

## 1. 关键概念：链式那一跳，小火箭叫「代理通过」

对应 mihomo 的 `dialer-proxy`。这是整个 iOS 配置里唯一说不清、也最容易卡住的字段——静态节点的「代理通过」选一个机场美国节点，链就成立了。

## 2. 静态节点（首页 → 右上 `+`）

📷 I07（添加节点表单，凭证打码）· 📷 I08（节点列表里显示 `SOCKS5 > SHADOWSOCKS`）

| 字段 | 值 |
|---|---|
| 类型 | **Socks5** |
| 地址 / 端口 / 用户 / 密码 | 静态 IP 的四元组 |
| 算法 | auto |
| 插件 | none |
| TCP 快速打开 | **关** |
| **UDP 转发** | **关**（防 QUIC 漏流的一环，对应模板里的 `udp: false`） |
| **代理通过** | **选一个机场美国节点** ← 链式就靠它 |
| 备注 | 例如 `静态住宅-US` |

**搭对了的标志**：节点列表里该节点显示成 **`SOCKS5 > SHADOWSOCKS`**（有箭头 = 链已成立），且它归到首页的「**本地节点**」分组下。

## 3. 规则（配置 → 当前 `.conf` → 编辑 → 规则 → 右上 `+`）

📷 I09（添加规则表单）· 📷 I10（两条规则已拖到最顶）

只需两条，加完**拖到规则列表最顶端**（别被前面的规则截胡）：

| 类型 | 域名 | 策略 |
|---|---|---|
| `DOMAIN-KEYWORD` | `claude` | **LOCAL-SERVERS** |
| `DOMAIN-KEYWORD` | `anthropic` | **LOCAL-SERVERS** |

「扩展匹配」「预匹配」两个开关都保持**关**。

> `LOCAL-SERVERS` 就是「本地节点」那个组，静态节点在里面。
> 两条 keyword 已覆盖 claude.ai / claude.com / claudeusercontent.com / claudemcpcontent.com / anthropic.com 全套，不必再加 DOMAIN-SUFFIX。
> 建议一并加上：`DOMAIN-SUFFIX` `hcaptcha.com`、`challenges.cloudflare.com` 和 `withpersona.com` → LOCAL-SERVERS（登录人机验证与订阅实名认证 Persona，不加会走机场节点）；可选兜底 `IP-CIDR` `160.79.104.0/23` 和 `153.61.224.0/22` → LOCAL-SERVERS（Anthropic 自有段）。

**防 QUIC（UDP）直连必查（所有人都要做，不只是 Duet）：**

静态节点关闭了「UDP 转发」后，如果配置文件对不支持 UDP 的节点默认采用直连回退，Safari 或 Claude App 发起的 QUIC（UDP/443）会绕过静态节点直接从国内网络出去。走「配置 → 带 ✔ 的配置 → 编辑纯文本」核对两处：

1. `[General]` 段确认（没有就补一行）：
   ```ini
   udp-policy-not-supported-behaviour = REJECT
   ```
2. `[Rule]` 正下方（排在上面所有 `LOCAL-SERVERS` 导流规则**之前**）建议显式加上按目的地的 UDP 拒绝：
   ```ini
   AND,((PROTOCOL,UDP),(DOMAIN-KEYWORD,claude)),REJECT-NO-DROP
   AND,((PROTOCOL,UDP),(DOMAIN-KEYWORD,anthropic)),REJECT-NO-DROP
   AND,((PROTOCOL,UDP),(DOMAIN-SUFFIX,hcaptcha.com)),REJECT-NO-DROP
   AND,((PROTOCOL,UDP),(DOMAIN-SUFFIX,challenges.cloudflare.com)),REJECT-NO-DROP
   AND,((PROTOCOL,UDP),(DOMAIN-SUFFIX,withpersona.com)),REJECT-NO-DROP
   AND,((PROTOCOL,UDP),(IP-CIDR,160.79.104.0/23)),REJECT-NO-DROP
   AND,((PROTOCOL,UDP),(IP-CIDR,153.61.224.0/22)),REJECT-NO-DROP
   ```
   保存后点「使用配置」。注意别点「更新配置」，它会用远程订阅覆盖你的本地修改。

### 用 Claude Duet 的话，再加这几条（2026-12-19）

iOS 不能按程序分流，Duet 连的非 Claude 域名要单独写。第 1 条是嵌套规则，图形表单不好填，走「配置 → 带 ✔ 的配置 → 编辑纯文本」，贴在 `[Rule]` 正下方，保存后点「使用配置」：

```
AND,((PROTOCOL,UDP),(IP-CIDR,34.186.249.240/32)),REJECT-NO-DROP
IP-CIDR,34.186.249.240/32,LOCAL-SERVERS,no-resolve
DOMAIN,o1158394.ingest.us.sentry.io,LOCAL-SERVERS
```

- 策略名以自己配置里 `DOMAIN-KEYWORD,claude` 那行为准，可能是 `LOCAL-SERVERS`，也可能直接是静态节点的名字。
- 前两条管**语音通话**：拒绝 UDP、让它改走 TCP，再把 TCP 导到静态 IP；不打语音可以不加。第三条是错误上报。
- 地址都是在 **Mac 版** Duet 上抓到的。语音服务器只有 IP、没有域名，哪天换了这两条会**静默失效**，所以长时间语音更建议在 Mac 上打。
- 规则已在真机上加好、`claude.ai` 出口验证通过；**手机上的语音走向还没实测**。查法：「数据 → 代理」打开「启用日志记录」，打一通，找 `34.186.249.240` 看策略。
- 确认 `[General]` 里有 `udp-policy-not-supported-behaviour = REJECT`：节点不支持 UDP 时直接拒绝，而不是直连。
- 别点「更新配置」，它会用远程版本覆盖本地修改。

## 4. 验收（必做，两条都要对）

📷 I11（claude.ai trace 页 `ip=` 行）· 📷 I12（cloudflare.com trace 页）

Safari 里依次打开：

| 地址 | 期望 |
|---|---|
| `https://claude.ai/cdn-cgi/trace` | 返回里的 `ip=` **等于静态 IP**，且 `loc=US` |
| `https://www.cloudflare.com/cdn-cgi/trace` | 返回里的 `ip=` **等于机场节点 IP**，≠ 静态 IP（部分 IEPL 机场节点会重置 `api.ipify.org`，用 Cloudflare trace 对照更稳） |

第二条尤其重要——它证明**没有全局误走静态 IP**（住宅 IP 带宽小、流量贵，全走上去会很难受）。

**再查一下 QUIC 有没有漏**：trace 页**连续刷新 4～5 次**（浏览器一般从第二次访问才开始用 QUIC），每次都看 `ip=`、`loc=`、`http=` 三行。每次都是静态 IP、`loc=US` 就没问题（`http=` 是 `http/2` 还是 `http/3` 都行）；只要有一次出现国内 IP 或 `loc=CN`，就是 QUIC 绕过规则直连了（Mac 上 2026-11 出过同样的事，见排障手册第 2 条）。这个方法只测得了 Safari，测不了 Claude App。

## 5. iOS 天然做不到的与手机端避坑要点

**无进程级分流能力。** Mac 版那套「按进程名圈住 Claude / Claude Helper」和「只拒浏览器的 QUIC」在手机上都不存在，只能做**域名 + IP 两层**。够用，但比 Mac 糙。

**2027-01 实战补充（避免手机端触发跨区与 KYC）：**

- **敏感操作时把首页默认节点也临时切到「美国」**：因为 iOS 没有进程分流，未被关键词命中的外围第三方请求会落到首页选中的机场节点。在注册、付款、身份认证期间，把小火箭首页选中的机场节点临时切到**与静态 IP 相同国家（美国）**，可避免同一会话跨洲分裂。
- **拔 SIM 卡或开飞行模式（连 Wi-Fi）+ 关定位**：确需在手机上操作支付或认证时，可拔出国内 SIM 卡（或开启飞行模式只连 Wi-Fi）并关闭定位权限，减少原生层面的国内运营商信号。
- **警惕 iOS 钥匙串残留与苹果内购风控**：iOS 上长按卸载 App **不会**清除系统底层钥匙串里的设备标记（除非整机抹除还原）。曾封过号的 iPhone **不要再安装原生 Claude App 或用苹果内购给新号付款**；尽量保持一机一号 / 一美区 Apple ID 一号。电脑端触发 Persona 需手机摄像头拍照时，直接用系统相机扫码在 **Safari** 里完成（记得提前补齐 `withpersona.com` 规则），也别用未清理的 iPhone 版 Chrome 混登 Claude。
- **多颗静态 IP 平滑切换**：若需要同时留着新旧静态 IP 备用，可在小火箭新建名为 `Claude` 的手选策略组（用 `ISP-` 前缀筛选本地节点）；换新 IP 时新建备注以 `ISP-` 开头的 Socks5 节点（关 UDP 转发、选好「代理通过」美国节点），再到策略组勾选切换即可，规则不用重写。

## 6. 红线不变

⚠️ **Mac 上不要装 Shadowrocket**。Mac 版会和 Clash Verge 抢系统路由，轻则规则失效、重则整机断网（排障手册第 1 条就是这个坑）。**手机版没有这个问题**——手机用小火箭、Mac 用 Clash Verge，两边同时用互不干扰。多台设备**共用同一个静态 IP 是推荐做法**（见 [FAQ](faq.md)）。
