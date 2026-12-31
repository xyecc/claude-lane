# 常见问题（FAQ）

> 回 [README](../README.md) · 卡住了先跑 `bash scripts/verify.sh`，再对照 [排障手册](troubleshooting.md)

## 一共要花多少钱？

机场订阅（你本来就有）+ 美国静态住宅 IP 约 $4–6/月（最低带宽档就够，流量只有 Claude 在用）。

## 我适合用这个方案吗？

**适合你，如果**：已经有能用的机场订阅；愿意在终端里敲几条命令、看得懂 agent 说的话；想解决的是"Claude 老提示异常/要验证/会话归属地乱跳"。

**不适合你，如果**：完全没接触过代理软件和终端（本方案的前提是 Claude Code 已经能对话，这本身就要求你的网络已经能用）；想找"装个 App 点一下就好"的方案（那不存在，链式代理必须改配置）；不愿意每月多花几美元买静态 IP。

## 静态住宅 IP 有什么要求？

见 README「准备三样东西」那张表——**最容易买错的是买成了轮换（Rotating）IP**，那个不能用。拿到新 IP 后建议花 1 分钟先验卡：用 `ipinfo.io` 看底层运营商（优先 `AT&T` / `Verizon` / `Spectrum` / `Frontier` / `Cox` 等本土宽带，避开代理转租子网），用 `scamalytics.com` 确认 `Proxy / VPN / Server` 与黑名单全为 `No` 且欺诈分低（优选 `< 25`）；复制四元组时注意选 **SOCKS5 端口号**（详见 [`account-safety.md`](account-safety.md) 第五节）。本仓库不推荐具体服务商（理由见文末「购买 / 下载渠道」）。

## 配完多久生效？

立即。但浏览器和桌面版有连接缓存，**必须 ⌘Q 重启**才切到新链路；claude.ai 的旧会话记录的还是老 IP，要手动撤销重登。

## 会影响我其他网站的速度吗？

不会。只有 Claude 流量走静态 IP，其余流量按规则走机场原有链路，不经过静态 IP。

## 订阅付款也要走静态 IP 吗？

**平时不需要，但本机要付 Claude 订阅或进 Billing 页时强烈建议开启。** `templates/optional-payment-rules.yaml`（v1.2.6 起已补齐第 0 节按目的地 UDP 拒绝）默认关闭，因为加了之后你在**任何网站**用 Stripe / Google Pay 付款都会走小带宽静态 IP；而且 Claude 订阅**中国大陆发行的卡全部不可用**（借记、信用卡都不行），只能用海外卡或虚拟卡。但机场规则通常自带 `stripe.com → 其他地区节点`，如果你在本机网页端付订阅费却没开这组规则，就会出现"claude.ai 在美国、Stripe 付款在新加坡/日本"的分裂——所以**付款期间建议启用该模板，或至少把机场默认节点临时切到美国**（详见 [`account-safety.md`](account-safety.md) 第四节）。

## 配砸了怎么恢复？

`bash scripts/rollback.sh --list` 看备份点，`bash scripts/rollback.sh [id]` 回滚（不给 id 就回滚最近一次）。一次部署的所有改动共用一个备份点，回滚会还原被改的文件、并删掉这次新建的文件，不会把你几个月前的配置翻出来。

## 多台设备能共用同一个静态 IP 吗？

能，而且推荐——"同一个住宅 IP 上有个人在多台设备用 Claude"本身就是很正常的画像，比每台机器一个 IP 更自然。带宽也够（Claude 流量很小）。注意：**每台机器都要各自部署一遍**（配置是写在本机 Clash 里的），而且模板升级后每台都要重新对齐（见排障手册第 10 条）。手机上的配法见 [`iphone-notes.md`](iphone-notes.md)。

## 静态 IP 到期忘续费会怎样？

Claude 流量会全部失败（Claude 组指着一个连不上的节点）。跑 `verify.sh` 第 4 项会红。续费后 IP 不变，什么都不用改。

## 换了机场 / 订阅更新了怎么办？

订阅自动更新不影响增强文件（这是用增强文件而不是直接改配置的原因）。换机场则要重跑一遍部署（美国节点名变了，US-Chain 里的名字要对齐）。

## 都配好了，为什么 Claude 有时候还是提示异常 / 要我验证？

先跑 `verify.sh` 定位是不是专线的问题：

- **六项全绿** → 不是专线的事。常见原因：claude.ai 里还挂着旧地区的活跃会话没撤销（最常见）；同一浏览器登了多个 Claude 账号；账号本身触发了别的风控或 Persona 核验（见 [`account-safety.md`](account-safety.md) 第四节）；或者就是 Anthropic 侧的临时抽风。**如果当场再次弹窗，保持页面别关，立刻跑 `bash scripts/verify.sh --snapshot`**，能抓出脱敏的真实出错请求与策略链归因（见排障手册第 15 条）。
- **第 4 项红**（出口不对）→ 静态 IP 挂了或到期，或链式的美国节点不通。
- **第 2 项红**（组指向错）→ 在 GUI 里手滑把组改了，改回去。
- **浏览器里异常但桌面版正常** → 典型 QUIC 漏流，见排障手册第 2 条；模板还停在 v1.2.2 及以前的，换 Safari / Edge 等浏览器也会漏，按 v1.2.3 对齐一次。

## 要不要把电脑的系统地区也改成美国？

**建议改**，代价接近零：系统设置 → 通用 → 语言与地区 → 地区选**美国**。出口 IP 是美国，设备侧也报美国，两边一致。**界面语言不用动**，保持中文完全没问题；地区只影响日期数字格式。时区**不强制**改（改了日历提醒会全部错位），取舍见 [`account-safety.md`](account-safety.md) 第三节。查当前值：`defaults read -g AppleLocale`（期望以 `_US` 结尾）。

## 怎么知道我这台机器的配置是不是过时了？

跑 `bash scripts/verify.sh`，末尾的 `[版本]` 一行会拿本机部署时记录的版本和仓库当前 `VERSION` 比对，落后会提示重新对齐（这就是排障手册第 10 条"配置漂移"的自动检测）。

## 我现在用的不是 Clash Verge（Surge / ClashX / sing-box……）怎么办？

agent 会帮你装 Clash Verge 并把订阅迁过来（订阅链接是通用的），原软件退出卸载即可——顺便排掉"双代理抢路由"这颗雷。执意留在原软件的，看 [`porting.md`](porting.md) 自己移植：那条路没验证过，不担保。

## 不用 Claude Code、用别的 agent（Codex / Grok CLI……）来跑行吗？

行，手册是给任何会读文件、会跑命令的 agent 写的。两点注意：

1. **它们不会自动读 `CLAUDE.md`**（找的是 `AGENTS.md` / `GROK.md`）。提示词里要明确点名：「完整读取 CLAUDE.md，不是 AGENTS.md，本仓库没有 AGENTS.md」。
2. **卡住的从来不是 agent，是环境。** 一台干净的 Mac 上 git / python3 都是 Xcode 命令行工具的壳命令，三个 agent 会卡在完全相同的安装弹框上——换 agent 解决不了依赖问题。正确顺序是先按排障手册第 11 条铺平依赖，再选 agent。

## 购买 / 下载渠道

| 服务 | 链接 | 备注 |
|---|---|---|
| Clash Verge Rev | [GitHub Releases](https://github.com/clash-verge-rev/clash-verge-rev/releases) | 官方唯一下载渠道；也可 `brew install --cask clash-verge-rev` |
| 美国静态住宅 IP | 自行选择服务商 | 要求见 README 那张表：美国 + 静态住宅 + SOCKS5，**别买轮换 IP** |
| 机场订阅 | 自行选择服务商 | 任一含美国节点的订阅即可（你现在能正常上网用的那个大概率就行，确认套餐里有美国节点） |
| Claude Desktop | [claude.ai/download](https://claude.ai/download) | 用桌面版的装 |
| Claude Code | `npm install -g @anthropic-ai/claude-code` | agent 执行的前提 |

> **为什么不写具体服务商**：一是这类服务用的人一多质量就掉（住宅 IP 段被滥用后照样会被风控），二是本仓库不想变成广告位。按 README 那张表的硬性要求去挑，任何满足条件的服务商都能用。

> ⚠️ **安全提示：** 静态 IP / 机场的账号密码只存在本机 Clash 的配置文件里，**绝不要提交进任何 git 仓库、贴进任何群聊**。
