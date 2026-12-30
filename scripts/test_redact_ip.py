"""只用模拟数据测试，不连接任何服务。"""

from pathlib import Path
import subprocess
import sys
import unittest

from redact_ip import Redactor


SCRIPT = Path(__file__).resolve().with_name("redact_ip.py")
V4 = "8.8.4.4"
V6 = "2001:4860:4860::8844"


class Redact(unittest.TestCase):
    def run_script(self, *args, text=""):
        return subprocess.run([sys.executable, "-I", "-S", str(SCRIPT), *args],
                              input=text, text=True, capture_output=True)

    def test_forms(self):
        r = Redactor()
        self.assertEqual(r.text("IPv6:" + V6), "IPv6:<PUBLIC_IP_1>")
        self.assertEqual(r.text("\\n" + V6), "\\n<PUBLIC_IP_1>")
        self.assertEqual(r.text("[::ffff:" + V4 + "]:80"), "[<PUBLIC_IP_2>]:80")
        self.assertEqual(r.text("8.8.\x1b[31m4.4\x1b[0m/32"), "<PUBLIC_IP_2>/32")
        self.assertEqual(r.text("https://[" + V6 + "]:443/ " + V4 + ":443"),
                         "https://[<PUBLIC_IP_1>]:443/ <PUBLIC_IP_2>:443")

    def test_leaves_private_and_versions(self):
        s = ("127.0.0.1:7897 localhost 10.0.0.1 192.168.0.1 172.16.0.1 198.18.0.3 "
             "100.64.1.2 169.254.1.1 ::1 fe80::1 fd00::1 ff02::1 ::ffff:10.0.0.1 "
             "2026-12-21 12:24:34 999.1.2.3 2.1.353 \x1b[32mOK\x1b[0m")
        self.assertEqual(Redactor().text(s), s)

    def test_leaves_css_pseudo_elements(self):
        s = "a::before { } p::after { } li::backdrop std::deque"
        self.assertEqual(Redactor().text(s), s)

    def test_pipe(self):
        proc = self.run_script("--text", text="当前 IP：" + V4 + "\n" + V4)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "当前 IP：<PUBLIC_IP_1>\n<PUBLIC_IP_1>")

    def test_usage(self):
        proc = self.run_script()
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
