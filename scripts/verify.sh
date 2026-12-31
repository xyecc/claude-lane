#!/usr/bin/env bash
# Claude 专线一键验证（六项）与出错当场脱敏归因快照（--snapshot）。
# 全绿 = 部署成功；红项对照 docs/troubleshooting.md
# 依赖：macOS 自带的 bash/curl/python3，无需额外安装

# 依赖自检：缺工具就直接说清楚怎么装，别让脚本跑到一半才炸
if [ "$(uname)" != "Darwin" ]; then
  printf '\033[31m本脚本只支持 macOS（用到 scutil / stat -f 等 macOS 专用命令）。其他平台见 docs/porting.md。\033[0m\n'
  exit 1
fi
MISSING=""
for c in python3 curl; do command -v "$c" >/dev/null 2>&1 || MISSING="$MISSING $c"; done
if [ -n "$MISSING" ]; then
  printf '\033[31m缺少依赖:%s\033[0m\n' "$MISSING"
  printf '  python3 缺失 → 跑一次 xcode-select --install（装 macOS 命令行工具，含 python3）\n'
  printf '  curl 缺失   → 极少见，通常是 PATH 被改坏了，检查你的 ~/.zshrc\n'
  exit 1
fi

HERE="$(cd "$(dirname "$0")" && pwd)"
SAVE_BASELINE=0
REDACT=0
SNAPSHOT=0
for arg in "$@"; do
  case "$arg" in
    --save-baseline) SAVE_BASELINE=1 ;;
    --redact) REDACT=1 ;;
    --snapshot) SNAPSHOT=1 ;;
    *) echo "用法: bash scripts/verify.sh [--redact] [--save-baseline] [--snapshot]" >&2; exit 2 ;;
  esac
done

# 只过滤最终报告，地址比较和本地基线仍用原值。非零退出码也要保留。
# --snapshot 默认强制脱敏（用于出错当场留证或发给别人排查）。
if [ "$REDACT" = 1 ]; then
  ARGS=()
  [ "$SAVE_BASELINE" = 1 ] && ARGS+=(--save-baseline)
  [ "$SNAPSHOT" = 1 ] && ARGS+=(--snapshot)
  set -o pipefail
  bash "$HERE/verify.sh" ${ARGS[@]+"${ARGS[@]}"} 2>&1 | python3 -I -S "$HERE/redact_ip.py" --text
  exit $?
fi

# socket / 内核日志的位置随 Verge 版本变（2.5.8 起 socket 在 /var/run/clash-verge-service/…，日志在 root 目录读不到），
# 一律交给 probe.sh 自动探测，别再写死。见 docs/compatibility.md
. "$HERE/probe.sh"      # 设置 CFG / GEN / SOCK（找不到为空）/ LOG（读不到为空）
STATE="$CFG/claude-lane-state.json"
FAIL=0
REPO_VERSION=$(tr -d '\r\n ' < "$(cd "$(dirname "$0")/.." && pwd)/VERSION" 2>/dev/null)
REPO_VERSION=${REPO_VERSION:-unknown}

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

ok()   { printf '  \033[32m✅ %s\033[0m\n' "$1"; }
bad()  { printf '  \033[31m❌ %s\033[0m\n' "$1"; FAIL=$((FAIL+1)); }
note() { printf '     %s\n' "$1"; }
warn() { printf '  \033[33m⚠️  %s\033[0m\n' "$1"; }
render() {
  local line
  while IFS= read -r line; do
    case "$line" in
      "OK "*)   printf '  \033[32m✅ %s\033[0m\n' "${line#OK }" ;;
      "NG "*)   printf '  \033[31m❌ %s\033[0m\n' "${line#NG }" ;;
      "WARN "*) warn "${line#WARN }" ;;
      "NOTE "*) note "${line#NOTE }" ;;
      *)        note "$line" ;;
    esac
  done
}
api() { curl -sS --max-time 8 --unix-socket "$SOCK" "http://localhost/$1" 2>/dev/null; }

# 端口自动发现：mixed-port → port(HTTP) → socks-port，都没有才用默认 7897
SCHEME="http"
PORT=""
if [ -r "$GEN" ]; then
  PORT=$(grep -E '^mixed-port:' "$GEN" | head -1 | grep -oE '[0-9]+')
  [ -z "$PORT" ] && PORT=$(grep -E '^port:' "$GEN" | head -1 | grep -oE '[0-9]+')
  if [ -z "$PORT" ]; then
    PORT=$(grep -E '^socks-port:' "$GEN" | head -1 | grep -oE '[0-9]+')
    [ -n "$PORT" ] && SCHEME="socks5h"
  fi
fi
PORT=${PORT:-7897}
PROXY="${SCHEME}://127.0.0.1:${PORT}"

# --snapshot 模式：按出错请求归因，只输出脱敏的请求状态与实时连接快照，不修改状态文件
if [ "$SNAPSHOT" = 1 ]; then
  {
    NOW_ISO=$(date '+%Y-%m-%dT%H:%M:%S%z')
    echo "== claude-lane 出错归因脱敏快照（${NOW_ISO}） =="
    echo "   本地代理端口: ${PROXY} | 控制 socket: ${SOCK:-不可达}"
    echo
    echo "[A] 关键目标 HTTP / 跳转 / 验证头即时抽测（不带 Cookie）"
    for mode_pair in "TUN直出|--noproxy|*" "混合端口|--proxy|${PROXY}"; do
      IFS='|' read -r mlabel mflag mval <<< "$mode_pair"
      for url in "https://claude.ai/" "https://claude.ai/cdn-cgi/trace" "https://claude.com/cdn-cgi/trace" "https://api.anthropic.com/cdn-cgi/trace" "https://www.cloudflare.com/cdn-cgi/trace"; do
        hdr="$TMP_DIR/snap.hdr"; body="$TMP_DIR/snap.body"; rm -f "$hdr" "$body"
        curl -sS --max-time 10 "$mflag" "$mval" -D "$hdr" -o "$body" "$url" 2>/dev/null
        rc=$?
        status=$(awk '{sub(/\r$/,"")} /^HTTP\//{code=$2} END{print code}' "$hdr" 2>/dev/null)
        loc_hdr=$(awk '{sub(/\r$/,"")} tolower($1)=="location:"{print $2}' "$hdr" 2>/dev/null | tail -1)
        cf_mit=$(awk '{sub(/\r$/,"")} tolower($1)=="cf-mitigated:"{print $2}' "$hdr" 2>/dev/null | tail -1)
        t_ip=$(grep '^ip=' "$body" 2>/dev/null | head -1 | cut -d= -f2 | tr -d '\r ')
        t_loc=$(grep '^loc=' "$body" 2>/dev/null | head -1 | cut -d= -f2 | tr -d '\r ')
        t_colo=$(grep '^colo=' "$body" 2>/dev/null | head -1 | cut -d= -f2 | tr -d '\r ')
        printf '  [%s] %-42s rc=%-2s http=%-4s' "$mlabel" "$url" "$rc" "${status:--}"
        [ -n "$t_ip" ] && printf ' ip=%s loc=%s colo=%s' "$t_ip" "${t_loc:-?}" "${t_colo:-?}"
        [ -n "$cf_mit" ] && printf ' cf-mitigated=%s' "$cf_mit"
        [ -n "$loc_hdr" ] && printf ' redirect=%s' "$loc_hdr"
        printf '\n'
      done
    done
    echo
    echo "[B] 同一时刻内核活动连接与命中策略链"
    if [ -n "$SOCK" ]; then
      api connections | python3 "$HERE/lanecheck.py" snapshot -
    else
      echo "  （mihomo API 不可达，无法读取实时连接）"
    fi
  } | python3 -I -S "$HERE/redact_ip.py" --text
  exit 0
fi

# 先拉一次 /proxies（供识别当前实际选中的静态节点，以及第 2 项最终节点检查复用）
PROXIES_FILE=""
if [ -n "$SOCK" ]; then
  PROXIES_RAW=$(api proxies)
  if [ -n "$PROXIES_RAW" ]; then
    PROXIES_FILE="$TMP_DIR/proxies.json"
    printf '%s' "$PROXIES_RAW" > "$PROXIES_FILE"
  fi
fi

# 自动发现：按 Claude 组【当前实际选中的最终静态节点】读取服务器地址（多静态节点时不再误取第一个备用节点）
ACTIVE_INFO=""
if [ -n "$PROXIES_FILE" ]; then
  ACTIVE_INFO=$(python3 "$HERE/lanecheck.py" active-static --proxies "$PROXIES_FILE" --config "$GEN" 2>/dev/null)
elif [ -r "$GEN" ]; then
  ACTIVE_INFO=$(python3 "$HERE/lanecheck.py" active-static --config "$GEN" 2>/dev/null)
fi
ACTIVE_NODE=$(printf '%s' "$ACTIVE_INFO" | cut -f1)
STATIC_IP=$(printf '%s' "$ACTIVE_INFO" | cut -f2)

echo "== Claude 专线验证 =="
echo "   当前静态节点: ${ACTIVE_NODE:-未找到} | 节点服务器: ${STATIC_IP:-未找到} | 本地代理端口: ${PORT}"
if [ -z "$STATIC_IP" ] && [ -z "$ACTIVE_NODE" ]; then
  bad "生成配置里找不到 US-Static 节点（Phase 3/4 没完成？）"
  echo
fi
[ -n "$LOG" ] || note "内核日志读不到（Verge 2.5.8 起写在 root 目录，正常）→ 第 1 项改用路由检查、第 5 项改用实时连接扫描"

TUN_OK=0
echo "[1/6] 内核与 TUN"
if [ -n "$SOCK" ]; then
  ok "mihomo API 可达（$(lane_mihomo_ver "$SOCK")，${SOCK}）"
else
  bad "mihomo API 不可达：Clash 没在跑，或 socket 不在已知位置（跑 bash scripts/probe.sh 看试过哪些路径，对照 docs/compatibility.md）"
fi
if [ -n "$LOG" ] && tail -50 "$LOG" 2>/dev/null | grep -q "Start TUN listening error"; then
  bad "TUN 启动失败（add route: file exists → 有其他 VPN 占路由，见排障手册第 1 条）"
elif [ -n "$SOCK" ]; then
  TUN_INFO=$(api configs | python3 -c 'import json,sys; t=json.load(sys.stdin).get("tun") or {}; print("on" if t.get("enable") else "off", t.get("device") or "")' 2>/dev/null)
  TUN_STATE=${TUN_INFO%% *}; TUN_DEV=${TUN_INFO#* }
  ROUTE_IF=$(route -n get 160.79.104.10 2>/dev/null | awk '/interface:/{print $2}')
  if [ "$TUN_STATE" != "on" ]; then
    bad "TUN 模式没开（Verge 设置里打开 TUN，保持规则模式）"
  elif { [ -n "$TUN_DEV" ] && [ "$ROUTE_IF" = "$TUN_DEV" ]; } || { [ -z "$TUN_DEV" ] && [ "${ROUTE_IF#utun}" != "$ROUTE_IF" ]; }; then
    ok "TUN 已接管路由（Anthropic 流量走 ${ROUTE_IF}）"
    TUN_OK=1
  else
    bad "Anthropic 流量路由到了 ${ROUTE_IF:-未知网卡}，不是 Clash 的 ${TUN_DEV:-TUN}——有别的 VPN 占着路由（排障手册第 1 条）"
  fi
else
  bad "API 不可达、日志也读不到，无法判断 TUN 状态"
fi

echo "[2/6] 策略组与最终节点"
if [ -z "$SOCK" ] || [ -z "$PROXIES_FILE" ]; then
  bad "跳过：mihomo API 不可达（见第 1 项）"
else
  OUT=$(python3 "$HERE/lanecheck.py" proxies "$PROXIES_FILE" --config "$GEN" 2>&1); RC=$?
  printf '%s\n' "$OUT" | render
  [ "$RC" -eq 0 ] || FAIL=$((FAIL+1))
fi

echo "[3/6] 规则完整性（含首条命中防截胡校验）"
if [ -z "$SOCK" ]; then
  bad "跳过：mihomo API 不可达（见第 1 项）"
else
  OUT=$(api rules | python3 "$HERE/lanecheck.py" rules - 2>&1); RC=$?
  printf '%s\n' "$OUT" | render
  [ "$RC" -eq 0 ] || FAIL=$((FAIL+1))
fi

echo "[4/6] 出口双验（关键：分开核验阶段，同时覆盖代理端口与 TUN）"

# 严格校验返回的是不是合法外网单播 IP（防止 HTML 报错页、空串、内网/保留/fake-ip 被误当成出口 IP；兼容 RFC 5737 文档测试网段）
valid_public_ip() {
  python3 - "$1" <<'PY' 2>/dev/null
import ipaddress, sys
s = (sys.argv[1] or "").strip()
a = ipaddress.ip_address(s)
if a.version == 6 and a.ipv4_mapped:
    a = a.ipv4_mapped
doc_nets = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("2001:db8::/32"),
)
fake_ip = ipaddress.ip_network("198.18.0.0/15")
cgnat = ipaddress.ip_network("100.64.0.0/10")
if a.is_loopback or a.is_link_local or a.is_multicast or a.is_unspecified:
    sys.exit(1)
if a.version == 4 and (a in fake_ip or a in cgnat):
    sys.exit(1)
ok = (a.is_global or any(a in n for n in doc_nets))
sys.exit(0 if ok else 1)
PY
}

# 诊断单次 curl 失败属于哪个阶段：端口拒绝 / CONNECT 失败 / DNS / TLS 握手中断 / 超时 / HTTP 状态异常 / 非法 IP
classify_curl_failure() {
  local rc="$1" hdr_file="$2" via_proxy="$3"
  local connect_code="" final_code=""
  if [ -f "$hdr_file" ]; then
    connect_code=$(awk '{sub(/\r$/,"")} /^HTTP\//{print $2; exit}' "$hdr_file" 2>/dev/null)
    final_code=$(awk '{sub(/\r$/,"")} /^HTTP\//{c=$2} END{print c}' "$hdr_file" 2>/dev/null)
  fi
  case "$rc" in
    7)
      if [ "$via_proxy" = "proxy" ]; then
        printf '本地代理端口连接被拒(rc=7)'
      else
        printf 'TCP连接被拒(rc=7)'
      fi ;;
    6)  printf 'DNS解析失败(rc=6)' ;;
    28) printf '请求超时(rc=28)' ;;
    35|51|58|60)
      if [ "$via_proxy" = "proxy" ] && [ "$connect_code" = "200" ]; then
        printf '代理CONNECT成功但远端TLS握手中断(rc=%s)' "$rc"
      else
        printf 'TLS握手失败(rc=%s)' "$rc"
      fi ;;
    52|56)
      if [ "$via_proxy" = "proxy" ] && [ -n "$connect_code" ] && [ "$connect_code" != "200" ]; then
        printf '代理CONNECT失败(HTTP %s, rc=%s)' "$connect_code" "$rc"
      elif [ "$via_proxy" = "proxy" ] && [ "$connect_code" = "200" ]; then
        printf '代理CONNECT成功但远端提前断开(rc=%s)' "$rc"
      else
        printf '连接重置/空响应(rc=%s)' "$rc"
      fi ;;
    0)
      if [ -n "$final_code" ] && [ "$final_code" != "200" ]; then
        printf 'HTTP状态异常(%s)' "$final_code"
      else
        printf '响应不含合法公网IP'
      fi ;;
    *)  printf 'curl错误(rc=%s)' "$rc" ;;
  esac
}

# probe_claude <mode:proxy|tun>：最多重试 3 次，保留每次失败阶段原因
# 结果写入全局变量：P_IP / P_LOC / P_TRIES / P_ERRS / P_LAST_RC
probe_claude() {
  local mode="$1"
  P_IP=""; P_LOC=""; P_TRIES=0; P_ERRS=""; P_LAST_RC=0
  local hdr="$TMP_DIR/claude_${mode}.hdr"
  while [ -z "$P_IP" ] && [ "$P_TRIES" -lt 3 ]; do
    [ "$P_TRIES" -gt 0 ] && sleep 2
    P_TRIES=$((P_TRIES+1))
    rm -f "$hdr"
    local out rc
    if [ "$mode" = "proxy" ]; then
      out=$(curl -sS --max-time 15 --proxy "$PROXY" -D "$hdr" https://claude.ai/cdn-cgi/trace 2>/dev/null)
      rc=$?
    else
      out=$(curl -sS --max-time 15 --noproxy '*' -D "$hdr" https://claude.ai/cdn-cgi/trace 2>/dev/null)
      rc=$?
    fi
    P_LAST_RC=$rc
    if [ "$rc" -eq 0 ]; then
      local cand_ip cand_loc fcode
      fcode=$(awk '{sub(/\r$/,"")} /^HTTP\//{c=$2} END{print c}' "$hdr" 2>/dev/null)
      cand_ip=$(printf '%s\n' "$out" | grep '^ip=' | head -1 | cut -d= -f2 | tr -d '\r ')
      cand_loc=$(printf '%s\n' "$out" | grep '^loc=' | head -1 | cut -d= -f2 | tr -d '\r ')
      if { [ -z "$fcode" ] || [ "$fcode" = "200" ]; } && [ -n "$cand_ip" ] && valid_public_ip "$cand_ip"; then
        P_IP="$cand_ip"
        P_LOC="$cand_loc"
        break
      fi
    fi
    local why
    why=$(classify_curl_failure "$rc" "$hdr" "$mode")
    P_ERRS="${P_ERRS:+${P_ERRS}; }第${P_TRIES}次${why}"
  done
}

# probe_normal <mode:proxy|tun>：依次尝试 cloudflare trace -> 1.1.1.1 trace -> api.ipify.org
# 解决部分机场节点在 TLS 阶段重置 ipify 导致整段双验误判端口不通的问题
# 结果写入：N_IP / N_LOC / N_SRC / N_ERRS / N_ALL_RC7
probe_normal() {
  local mode="$1"
  N_IP=""; N_LOC=""; N_SRC=""; N_ERRS=""; N_ALL_RC7=1
  local hdr="$TMP_DIR/norm_${mode}.hdr"
  local entry label url fmt
  for entry in \
    "cloudflare.com|https://www.cloudflare.com/cdn-cgi/trace|trace" \
    "1.1.1.1|https://1.1.1.1/cdn-cgi/trace|trace" \
    "api.ipify.org|https://api.ipify.org|plain"
  do
    IFS='|' read -r label url fmt <<< "$entry"
    rm -f "$hdr"
    local out rc
    if [ "$mode" = "proxy" ]; then
      out=$(curl -sS --max-time 10 --proxy "$PROXY" -D "$hdr" "$url" 2>/dev/null)
      rc=$?
    else
      out=$(curl -sS --max-time 10 --noproxy '*' -D "$hdr" "$url" 2>/dev/null)
      rc=$?
    fi
    [ "$rc" -ne 7 ] && N_ALL_RC7=0
    local fcode cand_ip="" cand_loc=""
    fcode=$(awk '{sub(/\r$/,"")} /^HTTP\//{c=$2} END{print c}' "$hdr" 2>/dev/null)
    if [ "$rc" -eq 0 ] && { [ -z "$fcode" ] || [ "$fcode" = "200" ]; }; then
      if [ "$fmt" = "trace" ]; then
        cand_ip=$(printf '%s\n' "$out" | grep '^ip=' | head -1 | cut -d= -f2 | tr -d '\r ')
        cand_loc=$(printf '%s\n' "$out" | grep '^loc=' | head -1 | cut -d= -f2 | tr -d '\r ')
      else
        cand_ip=$(printf '%s' "$out" | tr -d '\r\n ')
      fi
      if [ -n "$cand_ip" ] && valid_public_ip "$cand_ip"; then
        N_IP="$cand_ip"
        N_LOC="$cand_loc"
        N_SRC="$label"
        break
      fi
    fi
    local why
    why=$(classify_curl_failure "$rc" "$hdr" "$mode")
    N_ERRS="${N_ERRS:+${N_ERRS}; }${label}:${why}"
  done
}

BASE_IP=$(python3 - "$STATE" <<'PY' 2>/dev/null
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print(d.get("claude_exit_ip", "") if isinstance(d, dict) else "")
except Exception:
    print("")
PY
)

# ① 先测本地混合端口（无论普通探测是否失败，都继续测 Claude 出口，绝不跳过 Claude 核验）
probe_normal proxy
NORM_IP="$N_IP"; NORM_LOC="$N_LOC"; NORM_SRC="$N_SRC"; NORM_ERRS="$N_ERRS"; NORM_RC7="$N_ALL_RC7"
probe_claude proxy
TRACE_IP="$P_IP"; TRACE_LOC="$P_LOC"; TRACE_TRIES="$P_TRIES"; TRACE_ERRS="$P_ERRS"; TRACE_RC="$P_LAST_RC"

if [ -z "$TRACE_IP" ] && [ -z "$NORM_IP" ] && [ "$TRACE_RC" -eq 7 ] && [ "$NORM_RC7" -eq 1 ]; then
  bad "本地代理端口不通（${PROXY} 连接被拒 rc=7）"
  note "确认 Verge 设置→端口 里开启的端口类型和号码；本脚本按 mixed-port > port > socks-port 顺序自动发现"
else
  # 评估 Claude 出口（本地代理端口路径）
  if [ -z "$TRACE_IP" ]; then
    if [ -n "$BASE_IP" ]; then
      bad "claude.ai 出口变了：现在 请求失败（试了 ${TRACE_TRIES} 次）[${TRACE_ERRS}]，基线是 ${BASE_IP}"
    else
      bad "拿不到 claude.ai 的出口 IP：请求失败（试了 ${TRACE_TRIES} 次）[${TRACE_ERRS}]"
    fi
  else
    # 先校验所有时刻都必须成立的不变量：国家必须是 US，且不能与普通流量出口相同
    LOC_OK=1; SEP_OK=1
    if [ "${TRACE_LOC:-}" != "US" ]; then
      bad "出口国家是 ${TRACE_LOC:-未知}，不是 US（静态 IP 被回收换区或地理库异常？）"
      LOC_OK=0
    fi
    if [ -n "$NORM_IP" ] && [ "$TRACE_IP" = "$NORM_IP" ]; then
      bad "Claude 出口和普通流量出口相同（${TRACE_IP}）—— 说明 Claude 流量没走专线，或普通流量误走了静态节点"
      SEP_OK=0
    fi

    if [ "$LOC_OK" -eq 1 ] && [ "$SEP_OK" -eq 1 ]; then
      if [ -n "$BASE_IP" ]; then
        if [ "$TRACE_IP" = "$BASE_IP" ]; then
          ok "claude.ai 出口（端口 ${PORT}）= ${TRACE_IP} (${TRACE_LOC}) <- 与基线一致"
        elif [ "$SAVE_BASELINE" = "1" ] && [ -n "$NORM_IP" ]; then
          # 修复基线更新死锁：带 --save-baseline 且新出口已是合法 US 公网 IP、并与普通流量明确分离时，允许在全绿后更新基线
          warn "claude.ai 出口已变更：旧基线 ${BASE_IP} → 新出口 ${TRACE_IP} (${TRACE_LOC})（本次 --save-baseline 全绿后将写入新基线）"
        elif [ "$SAVE_BASELINE" = "1" ]; then
          bad "claude.ai 出口变了（旧基线 ${BASE_IP} → 现在 ${TRACE_IP}），但普通流量探测失败无法证明分流隔离，拒绝覆盖旧基线"
        else
          bad "claude.ai 出口变了：现在 ${TRACE_IP} (${TRACE_LOC})，基线是 ${BASE_IP}"
          note "静态 IP 换了/切到了备用静态节点？确认无误后用 bash scripts/verify.sh --save-baseline 更新基线"
        fi
      else
        ok "claude.ai 出口（端口 ${PORT}）= ${TRACE_IP} (${TRACE_LOC}) <- 与普通流量分离, 正常"
        if [ -n "$STATIC_IP" ] && [ "$TRACE_IP" != "$STATIC_IP" ]; then
          note "出口 ${TRACE_IP} 与配置里的服务器地址 ${STATIC_IP} 不同——这很正常（服务商入口≠住宅出口）"
        fi
        [ "$SAVE_BASELINE" = "1" ] || note "尚未记录出口基线，跑一次记下来：bash scripts/verify.sh --save-baseline"
      fi
    fi

    if [ "$TRACE_TRIES" -gt 1 ]; then
      note "claude.ai 第 ${TRACE_TRIES} 次请求才成功（前序异常：${TRACE_ERRS}）：静态 IP 线路有偶发断连。偶尔一次不用管；经常出现可考虑给 US-Chain 配 fallback 或排查静态节点"
    fi
  fi

  # 评估普通流量出口（本地代理端口路径）
  EXPECT_EXIT="${TRACE_IP:-$BASE_IP}"
  if [ -z "$NORM_IP" ]; then
    bad "普通流量出口探测全部失败（${NORM_ERRS}）—— 请检查机场默认策略组（Proxies / Final）当前节点是否可用"
  elif [ -n "$EXPECT_EXIT" ] && [ "$NORM_IP" = "$EXPECT_EXIT" ]; then
    bad "普通流量出口 = ${NORM_IP}，与 Claude 出口相同（有组误选了静态节点，见第 2 项）"
  else
    NORM_TAG="${NORM_LOC:+ (${NORM_LOC})}"
    ok "普通流量出口（端口 ${PORT}，经 ${NORM_SRC}）= ${NORM_IP}${NORM_TAG} <- 机场节点, 未误走静态"
    [ -n "$NORM_ERRS" ] && note "普通探测自动切换备选源（前序异常：${NORM_ERRS}）"
  fi
fi

# ② 当 TUN 处于开启接管状态时，再实测一次【TUN 直出】（显式 --noproxy '*'，模拟浏览器和桌面版的真实路径）
if [ "$TUN_OK" -eq 1 ] || [ "${CLAUDE_LANE_FORCE_TUN_PROBE:-0}" = "1" ]; then
  probe_claude tun
  TUN_CL_IP="$P_IP"; TUN_CL_LOC="$P_LOC"; TUN_CL_TRIES="$P_TRIES"; TUN_CL_ERRS="$P_ERRS"
  probe_normal tun
  TUN_NM_IP="$N_IP"; TUN_NM_LOC="$N_LOC"; TUN_NM_SRC="$N_SRC"; TUN_NM_ERRS="$N_ERRS"

  if [ -z "$TUN_CL_IP" ]; then
    bad "TUN 直出 claude.ai 请求失败（试了 ${TUN_CL_TRIES} 次）[${TUN_CL_ERRS}]"
  elif [ "${TUN_CL_LOC:-}" != "US" ]; then
    bad "TUN 直出 claude.ai 国家是 ${TUN_CL_LOC:-未知}，不是 US（TUN 路由可能被绕过）"
  elif [ -n "$TRACE_IP" ] && [ "$TUN_CL_IP" != "$TRACE_IP" ]; then
    bad "TUN 直出出口（${TUN_CL_IP}）与本地代理端口出口（${TRACE_IP}）不一致（检查系统代理或路由表）"
  elif [ -n "$BASE_IP" ] && [ "$SAVE_BASELINE" != "1" ] && [ "$TUN_CL_IP" != "$BASE_IP" ]; then
    bad "TUN 直出 claude.ai 出口（${TUN_CL_IP}）与基线（${BASE_IP}）不一致"
  elif [ -n "$TUN_NM_IP" ] && [ "$TUN_CL_IP" = "$TUN_NM_IP" ]; then
    bad "TUN 直出下 Claude 出口与普通流量出口相同（${TUN_CL_IP}）"
  else
    ok "claude.ai 出口（TUN 直出）= ${TUN_CL_IP} (${TUN_CL_LOC}) <- 与代理端口一致"
    [ "$TUN_CL_TRIES" -gt 1 ] && note "TUN 直出 claude.ai 第 ${TUN_CL_TRIES} 次才成功（前序异常：${TUN_CL_ERRS}）"
    if [ -z "$TRACE_IP" ]; then
      TRACE_IP="$TUN_CL_IP"
      TRACE_LOC="$TUN_CL_LOC"
    fi
  fi

  EXPECT_TUN="${TUN_CL_IP:-${TRACE_IP:-$BASE_IP}}"
  if [ -z "$TUN_NM_IP" ]; then
    bad "TUN 直出普通流量探测全部失败（${TUN_NM_ERRS}）"
  elif [ -n "$EXPECT_TUN" ] && [ "$TUN_NM_IP" = "$EXPECT_TUN" ]; then
    bad "TUN 直出普通流量出口 = ${TUN_NM_IP}，与 Claude 出口相同"
  else
    TUN_NM_TAG="${TUN_NM_LOC:+ (${TUN_NM_LOC})}"
    ok "普通流量出口（TUN 直出，经 ${TUN_NM_SRC}）= ${TUN_NM_IP}${TUN_NM_TAG} <- 与专线隔离"
  fi
fi

echo "[5/6] 漏流扫描"
if [ -n "$SOCK" ]; then
  OUT=$(api connections | python3 "$HERE/lanecheck.py" conns - 2>&1); RC=$?
  printf '%s\n' "$OUT" | render
  [ "$RC" -eq 0 ] || FAIL=$((FAIL+1))
fi
if [ -n "$LOG" ]; then
  ACTIVATED_AT=$(stat -f '%Sm' -t '%Y-%m-%d %H:%M:%S' "$GEN" 2>/dev/null)
  LEAK=$(awk -v start="[$ACTIVATED_AT" 'start == "[" || $0 >= start' "$LOG" 2>/dev/null \
         | tail -800 | grep -iE "claude|anthropic|datadoghq|statsig" | grep " using " \
         | grep -v "using Claude\[" | grep -v "using REJECT" | tail -5)
  if [ -z "$LEAK" ]; then
    ok "日志：本次激活后无 Claude/Anthropic 流量走到非 Claude 组"
  else
    bad "日志：本次激活后发现漏流记录（Claude 流量走了别的组）："
    echo "$LEAK" | while IFS= read -r l; do note "$l"; done
  fi
elif [ -z "$SOCK" ]; then
  bad "API 不可达、日志也读不到，漏流扫描无法进行"
fi

echo "[6/6] 其他 VPN 检测"
OTHERVPN=$(scutil --nc list 2>/dev/null | grep "(Connected)" | grep -iv tailscale)
if [ -z "$OTHERVPN" ]; then
  ok "无其他 VPN 在运行"
else
  bad "有其他 VPN 处于 Connected（会抢路由，必须断开）："
  note "$OTHERVPN"
fi

echo "[版本] 本机部署的模板版本 vs 仓库当前版本"
DEPLOYED_VERSION=$(python3 - "$STATE" <<'PY' 2>/dev/null
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print(d.get("template_version", "") if isinstance(d, dict) else "")
except Exception:
    print("")
PY
)
if [ -z "$DEPLOYED_VERSION" ]; then
  note "本机还没记录部署版本（跑一次 bash scripts/verify.sh --save-baseline 记下来）"
elif [ "$DEPLOYED_VERSION" = "$REPO_VERSION" ]; then
  ok "版本一致（${REPO_VERSION}）"
elif [ "$SAVE_BASELINE" = "1" ]; then
  note "本机记录是 ${DEPLOYED_VERSION}；本次 --save-baseline 全绿则改记为 ${REPO_VERSION}（前提：已按 templates/ 对齐并在 GUI 激活）"
else
  warn "配置漂移：本机是 ${DEPLOYED_VERSION}，仓库已到 ${REPO_VERSION}"
  note "仓库模板更新不会自动同步到已部署的机器（见排障手册第 10 条）。"
  note "让 agent 按最新 templates/ 重新对齐一次，GUI 激活后再跑 bash scripts/verify.sh --save-baseline"
fi

echo
# 记录/更新出口基线（只在全绿且出口 IP 为合法 US 地址时写，免得把出错状态记成基线）
if [ "$SAVE_BASELINE" = "1" ]; then
  if [ "$FAIL" -eq 0 ] && [ -n "${TRACE_IP:-}" ] && [ "${TRACE_LOC:-}" = "US" ] && valid_public_ip "$TRACE_IP"; then
    VERGE_VER=$(plutil -extract CFBundleShortVersionString raw \
      "/Applications/Clash Verge.app/Contents/Info.plist" 2>/dev/null || echo unknown)
    python3 - "$STATE" "$TRACE_IP" "${TRACE_LOC:-}" "$VERGE_VER" "$(date '+%F')" "$REPO_VERSION" <<'PY'
import json, sys
state, ip, loc, ver, day, tpl = sys.argv[1:7]
try:
    d = json.load(open(state, encoding="utf-8"))
    if not isinstance(d, dict):
        d = {}
except Exception:
    d = {}
d.update({"template_version": tpl, "claude_exit_ip": ip, "country": loc,
          "clash_verge": ver, "baseline_saved_at": day})
d.setdefault("installed_at", day)
with open(state, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False, indent=2)
PY
    printf '\033[32m已记录出口基线：%s (%s) → %s\033[0m\n' "$TRACE_IP" "${TRACE_LOC:-?}" "$STATE"
  else
    printf '\033[33m未记录基线：验证没有全绿，或没拿到合法 US 出口 IP（先把红项修完再记，旧基线保持不变）\033[0m\n'
  fi
fi

if [ "$FAIL" -eq 0 ]; then
  printf '\033[32m== 六项全部通过，部署成功 ==\033[0m\n'
else
  printf '\033[31m== %s 项未通过，对照 docs/troubleshooting.md 处理后重跑 ==\033[0m\n' "$FAIL"
fi
exit "$FAIL"
