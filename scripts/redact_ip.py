#!/usr/bin/env python3
"""把文本里的公网 IP 换成 <PUBLIC_IP_n>。只处理标准输入，不访问网络，不改原文件。

用法: python3 -I -S scripts/redact_ip.py --text < example.log
"""

import ipaddress
import re
import sys


# 先匹配 IPv6（包括内嵌 IPv4），再匹配单独的 IPv4。地址合法性由 ipaddress 判断。
_IPV4 = re.compile(r"(?<![0-9])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])")
_IPV6 = re.compile(
    r"(?:(?<![a-zA-Z0-9])|(?<=\\[nrt]))(?:[a-fA-F0-9]{1,4}:(?=[a-fA-F0-9]{0,4}:)|::)"
    r"[a-fA-F0-9:]{0,38}(?:\.[0-9]{1,3}){0,3}(?![a-zA-Z0-9])"
)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Redactor:
    """编号仅在本次调用内有效，重复地址使用同一编号。"""

    def __init__(self):
        self.labels = {}

    def replace(self, match):
        raw = match.group()
        try:
            addr = ipaddress.ip_address(raw)
        except ValueError:
            return raw
        if addr.version == 6 and addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        if not addr.is_global or addr.is_multicast:
            return raw
        if addr not in self.labels:
            self.labels[addr] = "<PUBLIC_IP_{}>".format(len(self.labels) + 1)
        return self.labels[addr]

    def text(self, s):
        if "." not in s and ":" not in s:
            return s
        plain = _ANSI.sub("", s) if "\x1b[" in s else s
        result = _IPV6.sub(self.replace, plain) if plain.count(":") >= 2 else plain
        if "." in result:
            result = _IPV4.sub(self.replace, result)
        return s if result == plain else result


def main():
    if sys.argv[1:] != ["--text"]:
        sys.exit("用法: python3 -I -S scripts/redact_ip.py --text < 文件")
    redactor = Redactor()
    for line in sys.stdin:
        sys.stdout.write(redactor.text(line))


if __name__ == "__main__":
    main()
