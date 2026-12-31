#!/usr/bin/env python3
"""claude-lane 的规则覆盖 / 最终节点 / 连接漏流判定与脱敏归因快照。

为什么单独成文件：这段"某个进程或域名实际命中哪条规则、最终落到哪个节点"的判断曾多次遇到静默失效——
  · 2026-07：Claude Code 的进程名是小写 claude，规则只写了 claude.exe，遥测漏了一段时间
  · 2026-11-02：Chrome 156 的网络进程改名为「Google Chrome Helper (Aperitif)」，
    精确名的 QUIC 拦截规则失效 → QUIC 不经规则直连（节点全是 udp:false）→ 国内 IP → claude.ai 报地区不可用；
    同一天还发现 Claude Code 原生安装版的进程名变成了版本号（如 2.1.316），进程规则同样失效
  · v1.2.3 起模板③最前面改为「按目的地」拒绝发往 Claude 的 UDP，不再只靠进程名
  · v1.2.6 起不再只看"规则列表里存不存在某条规则"，而是按顺序模拟【首条实际命中的规则】（防前面被 DIRECT/其他组截胡、
    防主域名 TCP 规则被误删却靠局部字段漏检），同时补齐 Datadog 日志域名与已启用支付域名的 UDP 拒绝核对、
    以及策略组到【最终底层节点】的链路核验。

用法：
  python3 lanecheck.py rules <RULES> [--ps FILE] [--proxies FILE] [--config FILE]
  python3 lanecheck.py proxies <PROXIES_JSON> [--config FILE]
  python3 lanecheck.py active-static [--proxies FILE] [--config FILE]
  python3 lanecheck.py conns <CONNS>
  python3 lanecheck.py snapshot <CONNS>

输出每行以 OK / NG / WARN / NOTE 开头（active-static 与 snapshot 除外）；有 NG 时退出码 1。
"""
import datetime
import ipaddress
import json
import os
import re
import subprocess
import sys

# 已知会联网的 Chrome 进程名。即使此刻 Chrome 没开，规则也必须覆盖它们（见 docs/compatibility.md）
KNOWN_CHROME = ["Google Chrome", "Google Chrome Helper", "Google Chrome Helper (Aperitif)"]
# Claude Code 原生安装版的可执行文件位置：旧版进程名是版本号，2.1.358+ 是 bundles/.../claude.app/Contents/MacOS/claude
CC_PATH = re.compile(r"/\.local/share/claude/versions/")
# Claude Duet 的主程序叫 Aibo、Helper 叫 AiboXxx，名字里没有 Claude，也只能按安装路径认
DUET_PATH = re.compile(r"/Applications/Claude Duet\.app/")

CLAUDE_DOMAINS = ("anthropic.com", "claude.ai", "claude.com", "claudeusercontent.com", "claudemcpcontent.com")
# 官方域名表里另外要求的：登录时的人机验证、错误上报（v1.2.5），以及订阅身份验证 Persona（v1.2.7）
EXTRA_DOMAINS = ("hcaptcha.com", "challenges.cloudflare.com", "withpersona.com", "browser-intake-us5-datadoghq.com")
TELEMETRY_HOST = "http-intake.logs.us5.datadoghq.com"
ANTHROPIC_CIDRS = ("160.79.104.0/23", "153.61.224.0/22")
REQUIRED_KEYWORDS = ("anthropic", "claude")
PAYMENT_DOMAINS = ("stripe.com", "stripecdn.com", "stripe.network", "pay.google.com", "payments.google.com")

# 所有必须显式导流到 Claude 组的域名，以及发往它们（含 IP 段）的 UDP 都必须按目的地拒绝（模板③第 0 节）
REQUIRED_TCP_DOMAINS = CLAUDE_DOMAINS + EXTRA_DOMAINS + (TELEMETRY_HOST,)
DEST_UDP = REQUIRED_TCP_DOMAINS + ANTHROPIC_CIDRS

ALIASES = {
    "processname": "PROCESS-NAME", "processnameregex": "PROCESS-NAME-REGEX",
    "processpath": "PROCESS-PATH", "processpathregex": "PROCESS-PATH-REGEX",
    "domainsuffix": "DOMAIN-SUFFIX", "domain": "DOMAIN", "domainkeyword": "DOMAIN-KEYWORD",
    "domainregex": "DOMAIN-REGEX", "network": "NETWORK", "dstport": "DST-PORT",
    "ipcidr": "IP-CIDR", "ipcidr6": "IP-CIDR6", "match": "MATCH", "final": "MATCH",
}
PROC_KINDS = ("PROCESS-NAME", "PROCESS-NAME-REGEX", "PROCESS-PATH", "PROCESS-PATH-REGEX")
POLICY_GROUP_TYPES = {"Selector", "URLTest", "Fallback", "LoadBalance"}
TERMINAL_BUILTINS = {"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE"}


def norm(kind):
    k = kind.strip()
    return ALIASES.get(k.lower().replace("-", ""), k.upper())


# ── 规则解析：同时认 API 写法和配置写法 ────────────────────────────────

def groups(s):
    """最外层括号里的一级子组。进程名自带括号或 mihomo API 的 '&&' / '||' 分隔也不怕：
    '((ProcessName,Claude Helper (GPU)) && (Network,udp))' -> ['ProcessName,Claude Helper (GPU)', 'Network,udp']"""
    s = s.strip()
    if s.startswith("(") and s.endswith(")"):
        # 仅当首尾括号确实配对时才剥离外层括号
        depth, paired = 0, True
        for i, ch in enumerate(s):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i < len(s) - 1:
                    paired = False
                    break
        if paired:
            s = s[1:-1].strip()
    # mihomo API 对 NOT 会渲染成 '!(...)'
    if s.startswith("!(") and s.endswith(")"):
        s = s[1:].strip()
    out, depth, start = [], 0, None
    for i, ch in enumerate(s):
        if ch == "(":
            if depth == 0:
                start = i + 1
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0 and start is not None:
                out.append(s[start:i])
                start = None
    return out


def parse_rule(r):
    """统一成 (kind, [(条件类型, 值)...], 目标)。
    API：{"type": "AND", "payload": "((ProcessName,X) && (Network,udp))", "proxy": "REJECT"}
    配置："AND,((PROCESS-NAME,X),(NETWORK,UDP)),REJECT"  /  "PROCESS-NAME,X,Claude" """
    if isinstance(r, dict):
        kind, payload, target = r.get("type", ""), r.get("payload", ""), r.get("proxy", "")
    else:
        kind, _, rest = r.strip().partition(",")
        if kind.upper() in ("AND", "OR", "NOT"):
            depth, end = 0, len(rest)
            for i, ch in enumerate(rest):
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            payload, target = rest[:end], rest[end + 1:].split(",")[0]
        elif norm(kind) == "MATCH":
            payload, target = "", rest.split(",")[0]
        else:
            parts = rest.split(",")
            payload, target = parts[0], (parts[1] if len(parts) > 1 else "")
    kind = norm(kind)
    if kind in ("AND", "OR", "NOT"):
        conds = []
        for g in groups(payload):
            k, _, v = g.partition(",")
            conds.append((norm(k), v.strip()))
        return kind, conds, target.strip()
    return kind, [(kind, payload.strip())], target.strip()


def format_rule(rule):
    kind, conds, target = rule
    if kind in ("AND", "OR", "NOT"):
        inner = ",".join(f"({k},{v})" for k, v in conds)
        return f"{kind},({inner}) -> {target}"
    if kind == "MATCH":
        return f"MATCH -> {target}"
    val = conds[0][1] if conds else ""
    return f"{kind},{val} -> {target}"


def load_rules(src):
    if src == "-":
        return [parse_rule(r) for r in json.load(sys.stdin)["rules"]]
    if src.endswith((".yaml", ".yml")):
        # 模板/增强文件：只取引号包起来的列表项（我们的模板全是这种写法）
        rules = []
        for line in open(src, encoding="utf-8"):
            m = re.match(r"""^\s*-\s*(["'])(.*?)\1\s*(#.*)?$""", line)
            if m and "," in m.group(2):
                rules.append(parse_rule(m.group(2)))
        return rules
    return [parse_rule(r) for r in json.load(open(src, encoding="utf-8"))["rules"]]


# ── 条件与首条规则模拟匹配 ─────────────────────────────────────────────

def cond_matches(cond, name, path):
    k, v = cond
    try:
        if k == "PROCESS-NAME":
            # mihomo 在 macOS/Windows 上对精确 ProcessName 忽略大小写（rules/common/process.go）
            return v.lower() == (name or "").lower()
        if k == "PROCESS-NAME-REGEX":
            return re.search(v, name or "") is not None
        if k == "PROCESS-PATH":
            return v == (path or "")
        if k == "PROCESS-PATH-REGEX":
            return re.search(v, path or "") is not None
    except re.error:
        return False
    return False


def port_matches(spec, port_str):
    if not port_str or not str(port_str).isdigit():
        return False
    p = int(port_str)
    for token in re.split(r"[,/]", spec.strip()):
        token = token.strip()
        if not token:
            continue
        if "-" in token:
            lo, _, hi = token.partition("-")
            if lo.isdigit() and hi.isdigit() and int(lo) <= p <= int(hi):
                return True
        elif token.isdigit() and int(token) == p:
            return True
    return False


def eval_cond(cond, pkt):
    """评估单个条件 (kind, val) 是否命中探测包 pkt={net, host, ip, name, path, port}"""
    k, v = cond
    host = (pkt.get("host") or "").lower().rstrip(".")
    ip_str = pkt.get("ip") or ""
    if k == "MATCH":
        return True
    if k == "NETWORK":
        return (pkt.get("net") or "").lower() == v.strip().lower()
    if k == "DST-PORT":
        return port_matches(v, pkt.get("port"))
    if k in PROC_KINDS:
        return cond_matches((k, v), pkt.get("name") or "", pkt.get("path") or "")
    if k == "DOMAIN":
        d = v.split(",")[0].strip().lower().rstrip(".")
        return bool(host) and host == d
    if k == "DOMAIN-SUFFIX":
        d = v.split(",")[0].strip().lower().rstrip(".")
        return bool(host) and (host == d or host.endswith("." + d))
    if k == "DOMAIN-KEYWORD":
        kw = v.split(",")[0].strip().lower()
        return bool(host) and bool(kw) and (kw in host)
    if k == "DOMAIN-REGEX":
        try:
            return bool(host) and re.search(v, host, re.I) is not None
        except re.error:
            return False
    if k in ("IP-CIDR", "IP-CIDR6"):
        cidr = v.split(",")[0].strip()
        if not ip_str:
            return False
        try:
            return ipaddress.ip_address(ip_str) in ipaddress.ip_network(cidr, strict=False)
        except ValueError:
            return False
    if k in ("AND", "OR", "NOT"):
        sub_str = v.strip()
        if sub_str.startswith("(!") and sub_str.endswith(")"):
            # mihomo API 把 NOT 的内部渲染成 (!(OR,(...)))，剥掉这层 '(!...)' 避免双重否定
            inner = sub_str[2:-1].strip()
            sk, _, sv = inner.partition(",")
            sub_conds = [(norm(sk), sv.strip())]
        else:
            sub_conds = []
            for g in groups(sub_str):
                sk, _, sv = g.partition(",")
                sub_conds.append((norm(sk), sv.strip()))
        if not sub_conds:
            return False
        if k == "AND":
            return all(eval_cond(sc, pkt) for sc in sub_conds)
        if k == "OR":
            return any(eval_cond(sc, pkt) for sc in sub_conds)
        return not any(eval_cond(sc, pkt) for sc in sub_conds)
    return False


def rule_matches_pkt(rule, pkt):
    kind, conds, _ = rule
    if not conds:
        return kind == "MATCH"
    if kind == "AND":
        return all(eval_cond(c, pkt) for c in conds)
    if kind == "OR":
        return any(eval_cond(c, pkt) for c in conds)
    if kind == "NOT":
        return not any(eval_cond(c, pkt) for c in conds)
    return eval_cond(conds[0], pkt)


def first_matching_rule(rules, pkt):
    for idx, r in enumerate(rules):
        if rule_matches_pkt(r, pkt):
            return idx, r
    return None, None


def blocks_udp443(rule, name, path):
    """这条规则会不会把该进程发往 443 的 UDP（QUIC）拒掉"""
    kind, conds, target = rule
    if kind != "AND" or target.upper() != "REJECT":
        return False
    procs = [c for c in conds if c[0] in PROC_KINDS]
    nets = [c for c in conds if c[0] == "NETWORK"]
    ports = [c for c in conds if c[0] == "DST-PORT"]
    others = [c for c in conds if c[0] not in PROC_KINDS + ("NETWORK", "DST-PORT")]
    if not procs or not nets or others:
        return False
    if not all(n[1].lower() == "udp" for n in nets):
        return False
    if ports and not all(p[1] == "443" for p in ports):
        return False
    return all(cond_matches(p, name, path) for p in procs)


def rejects_udp_to(rule, dest):
    """这条规则是不是「发往 dest 的 UDP 一律拒绝」，不带任何进程 / 端口条件"""
    kind, conds, target = rule
    if kind != "AND" or target.upper() != "REJECT":
        return False
    nets = [c for c in conds if c[0] == "NETWORK"]
    dsts = [c for c in conds if c[0] in ("DOMAIN-SUFFIX", "DOMAIN", "DOMAIN-KEYWORD", "IP-CIDR", "IP-CIDR6")]
    if len(dsts) != 1 or not nets or len(nets) + len(dsts) != len(conds):
        return False
    if not all(n[1].lower() == "udp" for n in nets):
        return False
    return dsts[0][1].split(",")[0].strip().lower() == dest.lower()


def routes_to_claude(rule, name, path):
    kind, conds, target = rule
    return target == "Claude" and kind in PROC_KINDS and cond_matches(conds[0], name, path)


def first_index(rules, pred):
    return next((i for i, r in enumerate(rules) if pred(r)), None)


def sample_ip_of(cidr):
    net = ipaddress.ip_network(cidr, strict=False)
    for host_ip in net.hosts():
        return str(host_ip)
    return str(net.network_address)


def probe_packets_for_dest(dest, net, port="443"):
    """构造非 Chrome/非 Claude 进程（如 Safari WebKit）的探测包，检验纯目的地规则的实际首条命中"""
    base = {"net": net, "name": "com.apple.WebKit.Networking",
            "path": "/System/Library/Frameworks/WebKit.framework/com.apple.WebKit.Networking", "port": port}
    try:
        ipaddress.ip_network(dest, strict=False)
        return [dict(base, host="", ip=sample_ip_of(dest))]
    except ValueError:
        return [dict(base, host=dest, ip=""), dict(base, host="sub." + dest, ip="")]


# ── 进程分类 ─────────────────────────────────────────────────────────

def browser_of(name):
    if name.startswith("Google Chrome"):
        return "Chrome"
    if name.startswith("Microsoft Edge"):
        return "Edge"
    if name.startswith("Brave Browser"):
        return "Brave"
    if name == "Arc" or name.startswith("Arc Helper"):
        return "Arc"
    return None


def is_claude_proc(name, path):
    # 注意 macOS 文件系统大小写不敏感时进程名可能是 Claude* 或 claude(.exe)
    return (name.startswith("Claude") or name in ("claude", "claude.exe")
            or bool(CC_PATH.search(path or "")) or bool(DUET_PATH.search(path or "")))


def running_procs(ps_file=None):
    """[(进程名, 完整路径)]，取法与 mihomo 一致：proc_pidpath 拿到【解析过符号链接】的可执行文件路径，
    进程名 = 路径最后一段。⚠️ 不能用 ps comm：Claude Code 经 ~/.local/bin/claude 符号链接启动时，
    ps 显示 claude，旧版原生安装在 mihomo 里看到的却是 versions/2.1.316（2026-11-02 实测）。"""
    if ps_file:
        lines = open(ps_file, encoding="utf-8").read().splitlines()
        return sorted({tuple(l.split("\t", 1)) for l in lines if "\t" in l})
    try:
        out = subprocess.run(["ps", "-axww", "-o", "pid=,comm="], capture_output=True, text=True).stdout
    except OSError:
        return []
    try:
        import ctypes
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        buf = ctypes.create_string_buffer(4096)
    except OSError:
        lib = None
    procs = set()
    for line in out.splitlines():
        pid, _, comm = line.strip().partition(" ")
        path = comm.strip()
        if lib is not None and pid.isdigit() and lib.proc_pidpath(int(pid), buf, 4096) > 0:
            path = buf.value.decode("utf-8", "replace")
        if path:
            procs.add((path.rsplit("/", 1)[-1], path))
    return sorted(procs)


# ── 策略组与最终底层节点解析 ─────────────────────────────────────────

def unquote_yaml_scalar(val):
    v = (val or "").strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        inner = re.sub(r"\\U([0-9a-fA-F]{8})", lambda m: chr(int(m.group(1), 16)), v)
        try:
            return json.loads(inner)
        except Exception:
            return inner[1:-1]
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        return v[1:-1].replace("''", "'")
    # 去掉行尾注释
    return re.sub(r"\s+#.*$", "", v).strip()


def parse_gen_proxies(gen_path):
    """从生成配置 clash-verge.yaml 的 proxies: 段提取每个节点的非敏感结构字段
    （只取 name / server / type / udp / dialer-proxy，绝不读取 username / password）。
    注意 serde_yaml 生成的列表项 '- ' 往往顶格写在第 0 列，不能用 (?=^\\S) 截断。"""
    if not gen_path or not os.path.isfile(gen_path):
        return {}
    text = open(gen_path, encoding="utf-8", errors="replace").read()
    m = re.search(r"(?m)^proxies:\s*\n(.*?)(?=^[A-Za-z0-9_][A-Za-z0-9_-]*\s*:|\Z)", text, re.DOTALL)
    if not m:
        return {}
    blk = m.group(1)
    nodes = {}
    cur = None
    for raw in blk.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # 行内字典写法: - {name: "🇺🇸 US-Static", type: socks5, server: 1.2.3.4, ...}
        if line.startswith("-") and "{" in line and "}" in line:
            inner = line[line.find("{") + 1:line.rfind("}")]
            item = {}
            for part in inner.split(","):
                if ":" not in part:
                    continue
                k, _, v = part.partition(":")
                k = k.strip().strip("\"'")
                if k in ("name", "server", "type", "udp", "dialer-proxy"):
                    item[k] = unquote_yaml_scalar(v)
            if item.get("name"):
                nodes[item["name"]] = item
            cur = None
            continue
        if re.match(r"^-\s+", line):
            cur = {}
            rest = re.sub(r"^-\s+", "", line)
            if ":" in rest:
                k, _, v = rest.partition(":")
                k = k.strip().strip("\"'")
                if k in ("name", "server", "type", "udp", "dialer-proxy"):
                    cur[k] = unquote_yaml_scalar(v)
                if cur.get("name"):
                    nodes[cur["name"]] = cur
            continue
        if cur is not None and ":" in line:
            k, _, v = line.partition(":")
            k = k.strip().strip("\"'")
            if k in ("name", "server", "type", "udp", "dialer-proxy"):
                cur[k] = unquote_yaml_scalar(v)
            if cur.get("name"):
                nodes[cur["name"]] = cur
    return nodes


def resolve_group_chain(proxies_map, start_name):
    """沿策略组的 now 一直追到最终底层节点，返回 (chain_list, leaf_obj, error_msg)。"""
    if start_name not in proxies_map:
        return [start_name], None, f"策略组/节点「{start_name}」不存在"
    chain = [start_name]
    seen = {start_name}
    cur = start_name
    while True:
        obj = proxies_map.get(cur)
        if not obj:
            return chain, None, f"指向的节点「{cur}」在内核里不存在"
        ptype = obj.get("type") or ""
        if ptype not in POLICY_GROUP_TYPES:
            return chain, obj, None
        nxt = obj.get("now")
        if not nxt:
            return chain, None, f"策略组「{cur}」尚未选择节点"
        chain.append(nxt)
        if nxt in seen:
            return chain, None, f"策略组循环引用: {' -> '.join(chain)}"
        seen.add(nxt)
        if nxt.upper() in TERMINAL_BUILTINS:
            return chain, {"name": nxt, "type": nxt}, None
        cur = nxt


def find_active_static(proxies_map, gen_nodes):
    """确定当前实际生效的静态节点名与服务器地址（优先按 Claude 组实际选中的最终底层节点查找，
    避免多静态节点时永远误取第一个 US-Static）。"""
    leaf_name = ""
    if proxies_map and "Claude" in proxies_map:
        chain, leaf, err = resolve_group_chain(proxies_map, "Claude")
        if not err and leaf and chain[-1].upper() not in TERMINAL_BUILTINS:
            leaf_name = chain[-1]
    if leaf_name and leaf_name in gen_nodes:
        return leaf_name, gen_nodes[leaf_name].get("server", "")
    # API 不可达或生成配置里未匹配到时，回退到生成配置里的第一个 US-Static* 节点
    for n, info in gen_nodes.items():
        if "US-Static" in n:
            return (leaf_name or n), info.get("server", "")
    return leaf_name, ""


def check_proxies(proxies_data, gen_path=None):
    """核对策略组链路与最终底层出口节点的实际属性（type=socks5、udp=false、dialer-proxy 指向有效前置组、无其他组误指静态节点）。"""
    proxies_map = proxies_data.get("proxies") if "proxies" in proxies_data else proxies_data
    gen_nodes = parse_gen_proxies(gen_path)
    ng = 0

    def say(tag, msg):
        nonlocal ng
        ng += tag == "NG"
        print(tag, msg)

    # ① Claude 组 → 最终底层静态节点
    c_chain, c_leaf, c_err = resolve_group_chain(proxies_map, "Claude")
    if c_err:
        say("NG", f"Claude 组异常：{c_err}")
        return ng
    leaf_name = c_chain[-1]
    chain_disp = " → ".join(c_chain)
    if leaf_name.upper() in TERMINAL_BUILTINS:
        say("NG", f"Claude 组最终落到了 {leaf_name}（{chain_disp}），没有走静态节点")
        return ng
    if "US-Static" not in leaf_name:
        say("NG", f"Claude 组指向 {chain_disp}（最终节点名不含 US-Static，疑似误选了普通机场节点）")
    else:
        say("OK", f"Claude 组 → {chain_disp}")

    # 核对最终静态节点的协议、udp:false 与 dialer-proxy
    leaf_type = (c_leaf.get("type") or gen_nodes.get(leaf_name, {}).get("type") or "").lower()
    if leaf_type and leaf_type != "socks5":
        say("NG", f"最终节点「{leaf_name}」类型是 {leaf_type}（必须为 socks5）")
    leaf_udp = c_leaf.get("udp")
    if leaf_udp is True or str(gen_nodes.get(leaf_name, {}).get("udp", "")).lower() == "true":
        say("NG", f"最终节点「{leaf_name}」开启了 UDP（必须设 udp: false，否则 QUIC 不会按预期被拒并回落 TCP）")

    dialer = (c_leaf.get("dialer-proxy")
              or c_leaf.get("dialerProxy")
              or gen_nodes.get(leaf_name, {}).get("dialer-proxy")
              or "US-Chain")

    # ② 前置链路组（US-Chain 或实际 dialer-proxy 指向的组）
    u_chain, u_leaf, u_err = resolve_group_chain(proxies_map, dialer)
    if u_err:
        say("NG", f"前置组「{dialer}」异常：{u_err}")
    else:
        u_leaf_name = u_chain[-1]
        u_disp = " → ".join(u_chain)
        if u_leaf_name.upper() in TERMINAL_BUILTINS:
            say("NG", f"前置组「{dialer}」最终落到了 {u_leaf_name}（国内直连静态 IP 通常不通）")
        elif u_leaf_name == leaf_name or "US-Static" in u_leaf_name:
            say("NG", f"前置组「{dialer}」指向了静态节点「{u_leaf_name}」（链式自环）")
        else:
            say("OK", f"{dialer} 组 → {u_disp}")

    if gen_nodes and leaf_name in gen_nodes and not gen_nodes[leaf_name].get("dialer-proxy"):
        say("NG", f"生成配置里「{leaf_name}」缺少 dialer-proxy（静态节点不能国内直连，必须走 US-Chain 链式代理）")

    # ③ 其他策略组（含嵌套组）不能最终落到任何静态节点
    static_names = {leaf_name} | {n for n in list(proxies_map.keys()) + list(gen_nodes.keys()) if "US-Static" in n}
    wrong = []
    for gname, gobj in sorted(proxies_map.items()):
        if gname in ("Claude", "GLOBAL") and gname == "Claude":
            continue
        if (gobj.get("type") or "") not in POLICY_GROUP_TYPES:
            continue
        # GLOBAL 仅在 mode=global 时生效，但即使选在 GLOBAL 也提醒避免切模式踩雷；非 Claude 组一律检查最终节点
        if gname == "Claude":
            continue
        g_chain, _, g_err = resolve_group_chain(proxies_map, gname)
        if not g_err and g_chain[-1] in static_names:
            if gname == "GLOBAL":
                say("WARN", f"GLOBAL 组当前指向静态节点（{g_chain[-1]}）：规则模式下不影响，但一旦误切全局模式会让全机流量灌进静态 IP")
            else:
                wrong.append(f"{gname}({'→'.join(g_chain[1:])})")
    if wrong:
        say("NG", f"这些策略组最终落到了静态节点（普通流量会走静态 IP）: {wrong}")
    else:
        say("OK", "无其他组误用静态节点")
    return ng


# ── 子命令：rules ────────────────────────────────────────────────────

def check_rules(rules, procs, proxies_data=None, gen_path=None):
    ng = 0

    def say(tag, msg):
        nonlocal ng
        ng += tag == "NG"
        print(tag, msg)

    first_claude = first_index(rules, lambda r: r[2] == "Claude")
    limit = len(rules) if first_claude is None else first_claude

    def quic_status(name, path):
        i = first_index(rules, lambda r: blocks_udp443(r, name, path))
        if i is None:
            return "missing"
        return "ok" if i < limit else "late"

    # ⓪ 按目的地拦截 UDP（最根本的一道：跟程序叫什么无关，且不能被前面的非 REJECT 规则截胡）
    miss_udp, late_udp, shadowed_udp = [], [], []
    for d in DEST_UDP:
        i = first_index(rules, lambda r: rejects_udp_to(r, d))
        if i is None:
            miss_udp.append(d)
            continue
        if i >= limit:
            late_udp.append(d)
        for port in ("443", "3478"):
            for pkt in probe_packets_for_dest(d, "udp", port=port):
                _, hit = first_matching_rule(rules, pkt)
                if hit is None or hit[2].upper() != "REJECT":
                    desc = f"{d} (被 {format_rule(hit) if hit else '无规则'} 抢先)"
                    if desc not in shadowed_udp:
                        shadowed_udp.append(desc)
                    break
    miss_kw_udp = [kw for kw in REQUIRED_KEYWORDS if first_index(rules, lambda r: rejects_udp_to(r, kw)) is None]
    if miss_udp:
        say("NG", "发往这些 Claude 地址的 UDP 没有按目的地拒绝（换个浏览器、程序一改名就会从国内 IP 直连）: %s"
            " —— 用模板③第 0 节" % miss_udp)
    if miss_kw_udp:
        say("NG", "缺少这些域名关键词的按目的地 UDP 拒绝: %s —— 用模板③第 0 节" % miss_kw_udp)
    if late_udp:
        say("NG", "这些按目的地的 UDP 拒绝排在 Claude 分流规则后面（必须在最前）: %s" % late_udp)
    if shadowed_udp:
        say("NG", "发往这些 Claude 地址的 UDP 被排在前面的非拒绝规则截胡: %s" % shadowed_udp)
    dest_ok = not (miss_udp or miss_kw_udp or late_udp or shadowed_udp)
    if dest_ok:
        say("OK", "发往 Claude 的 UDP 不论哪个程序发都会被拒绝（按目的地拦截，含遥测与验证域名）")

    # ① 浏览器 QUIC 拦截：已知的 Chrome 进程名 + 此刻真实在跑的浏览器进程，逐个对规则
    browsers = {}
    for n in KNOWN_CHROME:
        browsers[n] = ("", "Chrome")
    for n, p in procs:
        b = browser_of(n)
        if b:
            browsers[n] = (p, b)
    bad_chrome, late_chrome, bad_other = [], [], []
    for n, (p, b) in sorted(browsers.items()):
        st = quic_status(n, p)
        if st == "ok":
            continue
        if b == "Chrome":
            (late_chrome if st == "late" else bad_chrome).append(n)
        else:
            bad_other.append("%s(%s)" % (n, b))
    if bad_chrome:
        say("NG", "这些 Chrome 进程的 QUIC 没被拦截（会绕过规则直连，claude.ai 报地区不可用或显示日本）: %s"
            " —— 用模板③的 PROCESS-NAME-REGEX 那条，见排障手册第 2 条" % bad_chrome)
    if late_chrome:
        say("NG", "这些 Chrome 进程的 QUIC 拦截排在 Claude 分流规则后面（必须在最前）: %s" % late_chrome)
    if not bad_chrome and not late_chrome:
        running = sorted(n for n, (p, b) in browsers.items() if b == "Chrome" and p)
        say("OK", "Chrome QUIC 拦截覆盖所有已知/在跑的 Chrome 进程%s"
            % ("（在跑: %s）" % ", ".join(running) if running else ""))
    if bad_other and not dest_ok:
        say("WARN", "这些在跑的浏览器没有 QUIC 拦截，用它们开 claude.ai 会漏: %s —— 照模板③注释里的对照表补一条" % bad_other)

    # ② 不能有全局 UDP/443 拦截（误伤全机 HTTP/3）：只有协议/端口条件、没有限定程序或目的地的才算全局
    glb = [r for r in rules if r[0] == "AND" and r[2].upper() == "REJECT"
           and any(c[0] == "NETWORK" and c[1].lower() == "udp" for c in r[1])
           and all(c[0] in ("NETWORK", "DST-PORT") for c in r[1])]
    if glb:
        say("NG", "存在全局 UDP/443 REJECT（误伤全机 HTTP/3，应删除）")
    else:
        say("OK", "无全局 UDP/443 拦截")

    # ③ 关键域名、关键词、IP 段 TCP 导流：不仅要显式存在，还要校验【首条实际命中的 TCP 规则】确实指向 Claude（防前面被 DIRECT/其他组截胡）
    def has_domain(host):
        return any(r[0] in ("DOMAIN-SUFFIX", "DOMAIN")
                   and r[1][0][1].split(",")[0].strip().lower() == host.lower()
                   and r[2] == "Claude" for r in rules)

    def has_keyword(kw):
        return any(r[0] == "DOMAIN-KEYWORD"
                   and r[1][0][1].split(",")[0].strip().lower() == kw.lower()
                   and r[2] == "Claude" for r in rules)

    def has_cidr(cidr):
        return any(r[0] in ("IP-CIDR", "IP-CIDR6")
                   and r[1][0][1].split(",")[0].strip() == cidr
                   and r[2] == "Claude" for r in rules)

    miss_core = [d for d in ("anthropic.com", "claude.ai", "claude.com", "claudeusercontent.com") if not has_domain(d)]
    miss_kw = [kw for kw in REQUIRED_KEYWORDS if not has_keyword(kw)]
    miss_cidr = [c for c in ANTHROPIC_CIDRS if not has_cidr(c)]
    if not miss_core and not miss_kw and not miss_cidr:
        say("OK", "Claude 核心域名、关键词兜底与 Anthropic IP 段规则齐全")
    else:
        if miss_core:
            say("NG", "缺少核心域名导流规则（必须显式指向 Claude 组）: %s —— 用模板③第 4 节" % miss_core)
        if miss_kw:
            say("NG", "缺少域名关键词兜底规则（DOMAIN-KEYWORD,<词>,Claude）: %s —— 用模板③第 4 节" % miss_kw)
        if miss_cidr:
            say("NG", "缺少 Anthropic IP 段兜底规则（IP-CIDR,<段>,Claude,no-resolve）: %s —— 用模板③第 5 节" % miss_cidr)

    if has_domain(TELEMETRY_HOST):
        say("OK", "遥测域名规则存在")
    else:
        say("NG", "缺遥测域名规则（DOMAIN-SUFFIX,%s,Claude）——进程规则抓不到它，见排障手册第 9 条" % TELEMETRY_HOST)

    lack_extra = [d for d in ("claudemcpcontent.com",) + EXTRA_DOMAINS if not has_domain(d)]
    if lack_extra:
        say("NG", "这些 Claude 要用的域名没走 Claude 组（会从机场节点出去）: %s —— 用模板③第 4、4b 节" % lack_extra)
    else:
        say("OK", "人机验证、连接器、错误上报的域名规则存在")

    # 模拟 TCP/443 首条实际命中规则：抓出任何排在前面把 Claude 流量截胡到 DIRECT / REJECT / 其他组的规则
    shadowed_tcp = []
    tcp_targets = list(REQUIRED_TCP_DOMAINS) + list(ANTHROPIC_CIDRS) + [
        "future-anthropic-probe.invalid", "future-claude-probe.invalid"
    ]
    for d in tcp_targets:
        pkts = ([dict(net="tcp", host=d, ip="", name="com.apple.WebKit.Networking",
                      path="/System/Library/Frameworks/WebKit.framework/com.apple.WebKit.Networking", port="443")]
                if d.endswith(".invalid") else probe_packets_for_dest(d, "tcp", port="443"))
        for pkt in pkts:
            _, hit = first_matching_rule(rules, pkt)
            if hit is None or hit[2] != "Claude":
                # 若该项本来就在上面报过"缺规则"，不重复报"截胡"，只在存在截胡（hit 非空且目标不是 Claude/Match，或明确存在规则却没命中）时点名
                already_missing = (
                    d in miss_core or d in lack_extra or d in miss_cidr
                    or (d == TELEMETRY_HOST and not has_domain(TELEMETRY_HOST))
                    or (d.endswith(".invalid") and bool(miss_kw))
                )
                if not already_missing or (hit is not None and hit[0] != "MATCH"):
                    desc = f"{pkt['host'] or pkt['ip']} (实际首条命中: {format_rule(hit) if hit else '无匹配'})"
                    if desc not in shadowed_tcp:
                        shadowed_tcp.append(desc)
                break
    if shadowed_tcp:
        say("NG", "这些 Claude 目标被排在前面的规则抢先截胡（实际未走 Claude 组）: %s" % shadowed_tcp)
    else:
        say("OK", "首条可用规则核验通过（所有 Claude 域名与 IP 段未被前置规则截胡）")

    # ③b 已启用的可选支付规则 & 用户额外导进 Claude 组的自定义域名检查
    known_claude_set = {x.lower() for x in REQUIRED_TCP_DOMAINS + REQUIRED_KEYWORDS + ANTHROPIC_CIDRS}
    payment_set = {x.lower() for x in PAYMENT_DOMAINS}
    enabled_payment, extra_custom = [], []
    for kind, conds, target in rules:
        if target != "Claude" or kind not in ("DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "IP-CIDR", "IP-CIDR6"):
            continue
        dest = conds[0][1].split(",")[0].strip()
        dl = dest.lower()
        if dl in known_claude_set:
            continue
        if dl in payment_set:
            if dest not in enabled_payment:
                enabled_payment.append(dest)
        else:
            if dest not in extra_custom:
                extra_custom.append(dest)

    if enabled_payment:
        pay_no_udp, pay_shadow = [], []
        for d in enabled_payment:
            for pkt in probe_packets_for_dest(d, "udp", port="443"):
                _, hit = first_matching_rule(rules, pkt)
                if hit is None or hit[2].upper() != "REJECT":
                    pay_no_udp.append(d)
                    break
            for pkt in probe_packets_for_dest(d, "tcp", port="443"):
                _, hit = first_matching_rule(rules, pkt)
                if hit is None or hit[2] != "Claude":
                    pay_shadow.append(f"{d}({format_rule(hit) if hit else '无'})")
                    break
        if pay_no_udp:
            say("NG", "已启用可选支付规则，但这些支付域名缺少按目的地的 UDP 拒绝（QUIC 会跳过静态节点漏流）: %s"
                " —— 照 templates/optional-payment-rules.yaml 在第 0 节补齐" % pay_no_udp)
        if pay_shadow:
            say("NG", "这些已启用的支付域名被前置规则截胡: %s" % pay_shadow)
        if not pay_no_udp and not pay_shadow:
            say("OK", "可选支付规则已启用且配齐 UDP 拒绝（%s）" % ", ".join(enabled_payment))

    if extra_custom:
        custom_no_udp = []
        for d in extra_custom:
            for pkt in probe_packets_for_dest(d, "udp", port="443"):
                _, hit = first_matching_rule(rules, pkt)
                if hit is None or hit[2].upper() != "REJECT":
                    custom_no_udp.append(d)
                    break
        extra_note = f"（其中缺 UDP 拒绝: {custom_no_udp}）" if custom_no_udp else ""
        say("WARN", "检测到 %d 条非 Claude 规则也指向 Claude 组: %s%s —— 共用静态 IP 会扩大暴露面，请确认是否必要"
            % (len(extra_custom), extra_custom, extra_note))

    # ④ 真实在跑的 Claude 进程：必须被进程规则导进 Claude 组（且为首条命中），且 UDP 被拒
    claude = [(n, p) for n, p in procs if is_claude_proc(n, p)]
    if not claude:
        say("WARN", "当前没有 Claude 进程在跑，跳过进程规则核对（开着 Claude 桌面版 / Claude Code 再跑一次更准）")
    else:
        unrouted, shadowed_proc, noquic = [], [], []
        for n, p in claude:
            if first_index(rules, lambda r: routes_to_claude(r, n, p)) is None:
                unrouted.append(n)
            else:
                # 核对该进程访问任意非 Claude 第三方域名（如 sentry/telemetry）时，首条命中的 TCP 规则是否真的是 Claude
                _, hit = first_matching_rule(rules, {"net": "tcp", "host": "example-thirdparty.org",
                                                     "ip": "", "name": n, "path": p, "port": "443"})
                if hit is None or hit[2] != "Claude":
                    shadowed_proc.append(f"{n}({format_rule(hit) if hit else '无'})")
            if quic_status(n, p) != "ok":
                noquic.append(n)
        if unrouted:
            say("NG", "这些在跑的 Claude 进程没有进程规则（非 Anthropic 域名的请求会漏到默认节点）: %s"
                " —— Claude Code 原生安装版与 Claude Duet（Aibo）都要用模板③的 PROCESS-PATH-REGEX" % unrouted)
        if shadowed_proc:
            say("NG", "这些在跑的 Claude 进程被前置规则截胡: %s" % shadowed_proc)
        if noquic:
            say("NG", "这些在跑的 Claude 进程的 UDP 没被拒绝（排在导流规则前）: %s" % noquic)
        if not unrouted and not shadowed_proc and not noquic:
            say("OK", "在跑的 Claude 进程都有规则（%s）" % ", ".join(sorted({n for n, p in claude})))

    # ⑤ 若同时传入了 /proxies 数据，一并核对 Claude 策略组指向的最终底层节点
    if proxies_data is not None:
        ng += check_proxies(proxies_data, gen_path=gen_path)
    return ng


# ── 子命令：conns 与 snapshot ────────────────────────────────────────

def is_claude_host(host):
    h = (host or "").lower().rstrip(".")
    try:   # 只有 IP、没有域名的连接（浏览器自己解析了 DNS 时会这样）按 Anthropic IP 段认
        in_cidr = any(ipaddress.ip_address(h) in ipaddress.ip_network(n) for n in ANTHROPIC_CIDRS)
    except ValueError:
        in_cidr = False
    return (any(h == d or h.endswith("." + d) for d in CLAUDE_DOMAINS + EXTRA_DOMAINS)
            or "anthropic" in h or "claude" in h or h == TELEMETRY_HOST or in_cidr)


def check_conns(data):
    conns = data.get("connections") or []
    leaks, seen, relevant = [], set(), 0
    for c in conns:
        m = c.get("metadata", {})
        host = m.get("host") or m.get("sniffHost") or m.get("destinationIP") or "?"
        name, path = m.get("process") or "", m.get("processPath") or ""
        net, port = (m.get("network") or "").lower(), str(m.get("destinationPort") or "")
        chains = c.get("chains") or []
        why = None
        if net == "udp" and port == "443" and browser_of(name) == "Chrome":
            why = "Chrome 的 QUIC 没被拦截"
        elif net == "udp" and is_claude_host(host):
            why = "发往 Claude 的 UDP 没被拒绝"
        elif net == "udp" and is_claude_proc(name, path):
            why = "Claude 进程的 UDP 没被拒绝"
        elif is_claude_host(host) or is_claude_proc(name, path):
            relevant += 1
            if "Claude" not in chains:
                why = "Claude 流量没走 Claude 组"
        if why:
            key = (why, host, name, tuple(chains))
            if key not in seen:
                seen.add(key)
                leaks.append("%s：%s %s:%s ← %s，规则=%s，走了 %s" % (
                    why, net, host, port, name or "进程未知",
                    c.get("rule") or "（空：规则全被跳过，直连了）", " < ".join(chains) or "?"))
    for l in leaks[:8]:
        print("NG", l)
    if len(leaks) > 8:
        print("NG", "……另有 %d 条" % (len(leaks) - 8))
    if not leaks:
        print("OK", "实时连接里没有漏流（检查了 %d 条 Claude 相关连接）" % relevant)
    if relevant == 0:
        print("NOTE", "此刻没有 Claude 相关连接可查——开着 claude.ai 网页 / Claude 桌面版再跑一次更准")
    return len(leaks)


def print_snapshot(data):
    """按出错请求归因的脱敏实时连接快照（仅保留时间、协议:端口、进程名、目标主机、命中规则与策略链，公网 IP 自动打码）。"""
    import redact_ip
    redactor = redact_ip.Redactor()
    now_str = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    conns = data.get("connections") or []
    rows = []
    for c in conns:
        m = c.get("metadata") or {}
        host = m.get("host") or m.get("sniffHost") or m.get("destinationIP") or "?"
        name, path = m.get("process") or "", m.get("processPath") or ""
        net, port = (m.get("network") or "").lower(), str(m.get("destinationPort") or "")
        start = (c.get("start") or "")[:19].replace("T", " ")
        rule = c.get("rule") or "(空:直连)"
        rpay = c.get("rulePayload") or ""
        rule_disp = f"{rule}({rpay})" if rpay else rule
        chains = " < ".join(c.get("chains") or []) or "?"
        if (is_claude_host(host) or is_claude_proc(name, path)
                or browser_of(name) is not None or net == "udp"):
            rows.append(redactor.text(
                f"  {start or now_str} | {net}:{port:<5} | {name or '进程未知':<30} | {host} | {rule_disp} | {chains}"
            ))
    print(f"== 实时连接归因快照（{now_str}，共筛选 {len(rows)}/{len(conns)} 条，公网 IP 已打码） ==")
    print("  建连时间            | 协议:端口 | 进程名                         | 目标主机 | 命中规则 | 策略链")
    if not rows:
        print("  （当前无浏览器 / Claude / UDP 活动连接——请在复现地区提示的当场保持页面打开立即运行）")
    else:
        for r in rows[:60]:
            print(r)
        if len(rows) > 60:
            print(f"  ……另有 {len(rows) - 60} 条已省略")
    return 0


def get_opt(argv, flag):
    if flag in argv:
        idx = argv.index(flag)
        if idx + 1 < len(argv):
            return argv[idx + 1]
    return None


def load_json_arg(src):
    if not src:
        return None
    return json.load(sys.stdin) if src == "-" else json.load(open(src, encoding="utf-8"))


def main(argv):
    if not argv or argv[0] not in ("rules", "proxies", "active-static", "conns", "snapshot"):
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "rules":
        if len(argv) < 2:
            print(__doc__)
            return 2
        ps_file = get_opt(argv, "--ps")
        px_file = get_opt(argv, "--proxies")
        cfg_file = get_opt(argv, "--config")
        px_data = load_json_arg(px_file) if px_file else None
        return 1 if check_rules(load_rules(argv[1]), running_procs(ps_file), px_data, cfg_file) else 0
    if cmd == "proxies":
        if len(argv) < 2:
            print(__doc__)
            return 2
        cfg_file = get_opt(argv, "--config")
        return 1 if check_proxies(load_json_arg(argv[1]), gen_path=cfg_file) else 0
    if cmd == "active-static":
        px_file = get_opt(argv, "--proxies")
        cfg_file = get_opt(argv, "--config")
        px_raw = load_json_arg(px_file) if px_file else {}
        px_map = (px_raw.get("proxies") if isinstance(px_raw, dict) and "proxies" in px_raw else px_raw) or {}
        node, srv = find_active_static(px_map, parse_gen_proxies(cfg_file))
        print(f"{node}\t{srv}")
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    data = load_json_arg(argv[1])
    if cmd == "snapshot":
        return print_snapshot(data)
    return 1 if check_conns(data) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
