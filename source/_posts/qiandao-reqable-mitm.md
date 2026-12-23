---
title: 千岛 App 福袋/拍卖流量抓包：Reqable 抓不到的原因与自建 MITM 方案
date: 2026-12-23 20:48:00
updated: 2026-12-23 20:48:00
categories: 逆向
tags:
  - 抓包
  - MITM
  - Reqable
  - Android
description: 千岛 App 福袋/拍卖接口在 Reqable 里抓不到的原因定位：Flutter 页面流量绕过 VPN fake-IP 直连公网，以及自建 MITM 的解决办法。
---

- 问题定位与解决：2026/12/17
- 文档整理：2026/12/23
- 适用环境：一加6（LineageOS 22.2 / Android 15 / SukiSU Ultra root）、千岛 App `tech.echoing.kuril` v6.70.0（versionCode 1300）、PC Windows 11（IP `192.168.31.173`）

## 1. 背景与现象

手机端当时已经把常规抓包链路打通：

- 手机装 Reqable App（`com.reqable.android`），走 **VpnService（NetBare）全量捕获**，并与 PC 端 Reqable（`192.168.31.173:9000`）联通；
- Reqable CA 通过官方 KSU 模块 `reqable-magisk`（Reqable Certificate Installer）装进系统证书库（Android 15 实际生效路径是 `/apex/com.android.conscrypt/cacerts`）；
- 过 360 加固检测也已解决（SukiSU 内置 Zygisk，不用 ReZygisk，详见《千岛_过360检测与抓包打通记录_20261208.md》）。

但存在一个现象：**`/now`、`/collect`、`/config` 等请求能抓到明文，福袋列表（`c2c-web/v1/luckybag/list`）、拍卖（`c2c-web/v1/auctioneer/*`）等接口在 Reqable 里一条都看不到**。换 `settings put global http_proxy` 的 HTTP 代理模式也一样抓不到（代理模式只拦 TCP，且更多流量绕过，已弃用）。

## 2. 定位过程

### 2.1 查千岛进程实际连接的 socket

千岛的 uid 是 `10192`（可用 `adb shell dumpsys package tech.echoing.kuril | grep userId=` 或 `adb shell stat -c %u /data/data/tech.echoing.kuril` 确认）。直接看内核连接表：

```bash
adb shell "su -c 'cat /proc/net/tcp /proc/net/tcp6'"
```

按 uid 过滤（`/proc/net/tcp` 的 uid 列）发现 uid 10192 的 TCP 连接里有：

```
192.168.31.132:46868 -> 47.101.32.216:443   state=01   # 真实公网 IP，直连 wlan0
```

同时在手机上解析域名：

```
api.qiandao.cn -> 198.18.0.7    # Reqable VPN 的 fake-IP（198.18.x.x）
api.qiandao.com -> 198.18.x.x
```

而且 logcat 显示福袋页是 Flutter 页面（`EchoFlutterActivity`）。

### 2.2 确认 47.101.32.216 是什么

在 PC 上直接连 `47.101.32.216:443` 抓证书：

```
subject: CN=*.qiandao.cn
SAN: ['*.qiandao.cn', 'qiandao.cn']
```

确认它正是 `api.qiandao.cn` 的源站 IP。

### 2.3 反证：确实是「绕开了 VPN」

在手机上故意掐断 uid 10192 走 wlan0 的 443 连接：

```bash
adb shell "su -c 'iptables -I OUTPUT -o wlan0 -m owner --uid-owner 10192 -p tcp --dport 443 -j REJECT'"
```

回到 App 刷新福袋页，页面直接变成「暂无相关商品」——接口确实断了。证明：

- **福袋/拍卖这些请求走的是 wlan0 直连，没有进入 tun0/VPN**（虽然 DNS 被 VPN 劫持成了 fake-IP，但 Flutter/Dart 这一侧的 socket 用的是真实 IP 直连）；
- 所以不是证书问题、也不是 Reqable 没开，而是 **Reqable 的 VpnService 根本看不到这些流量**。

> 顺带试过 Android 的「始终开启 VPN + 阻止未使用 VPN 的连接」：`settings put secure always_on_vpn_app com.reqable.android` + `always_on_vpn_lockdown 1`，无效（Flutter 仍走 wlan0 直连），测试后已还原为 `null`。

## 3. 解决思路：自建 MITM + iptables DNAT 强制改道

既然流量绕开了 VPN，就不指望 VPN 了，直接用内核的 `nat OUTPUT` 规则把这部分流量**重定向到 PC 上自己写的 TLS MITM 服务器**：

```
千岛 App (uid 10192)
   │  connect 47.101.32.216:443（走 wlan0，不进 VPN）
   │  iptables -t nat OUTPUT：uid 10192 的 tcp/443 DNAT 到 PC:9443
   ▼
PC 192.168.31.173:9443  mitm_server.py（自签 CA 签发的 *.qiandao.cn leaf 证书）
   │  ① 读 TLS ClientHello（顺手记 JA3）
   │  ② TLS 解密 → 记录请求头/体到 _mitm/captured.jsonl（明文）
   │  ③ 用 http.client 原样转发到真实 host:443，响应回给手机
   ▼
api.qiandao.cn (真实站点)
```

能成功的关键点：

1. **证书要被 App 信任**：自签一张 CA（`CN=QD-Mitm-CA`），再用它签 `*.qiandao.cn / *.qiandao.com` 的 leaf 证书，把 CA 证书（按 `subject_hash_old` 命名成 `36e8d6a4.0`）**放进 `reqable-magisk` 模块的 `system/etc/security/cacerts/` 目录**，再跑一次模块的 `post-fs-data.sh` 让 tmpfs 覆盖生效——等于复用 Reqable 官方模块已有的系统级证书安装机制，Flutter / OkHttp 都会信任。
2. **DNAT 在 OUTPUT 链按 uid 精确改道**：只对 uid 10192 的 443 生效，不影响其他 App。
3. PC 的 MITM 服务器用 Python 标准库 `ssl` 起服务端、`http.client.HTTPSConnection` 转发；只协商 HTTP/1.1（`ctx.set_alpn_protocols(["http/1.1"])`），对 App 侧透明。

## 4. 实施步骤（可复现）

### 4.1 PC 端生成 CA 与 leaf 证书

在 `_apk_analysis/_mitm/` 目录下执行（PowerShell / Git Bash 均可，需 openssl）：

```bash
cd "D:/work/2025-06-19(qiandao_spider)/_apk_analysis/_mitm"

# 自签 CA
openssl genrsa -out ca.key 2048
openssl req -x509 -new -nodes -key ca.key -sha256 -days 365 -subj "/CN=QD-Mitm-CA" -out ca.crt

# leaf 证书配置（SAN 覆盖所有千岛域名）
cat > san.cnf <<'EOF'
[req]
distinguished_name=dn
[dn]
[ext]
subjectAltName=DNS:*.qiandao.cn,DNS:qiandao.cn,DNS:*.qiandao.com,DNS:qiandao.com,DNS:api.qiandao.cn,DNS:api.qiandao.com
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
EOF

openssl genrsa -out leaf.key 2048
openssl req -new -key leaf.key -subj "/CN=*.qiandao.cn" -out leaf.csr
openssl x509 -req -in leaf.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out leaf.crt -days 365 -sha256 -extfile san.cnf -extensions ext

# 查看 CA 的 Android 证书文件名（subject_hash_old）
openssl x509 -in ca.crt -noout -subject_hash_old
# 输出 36e8d6a4
```

### 4.2 把自签 CA 装进手机系统信任库（复用 reqable-magisk 模块）

```bash
export MSYS_NO_PATHCONV=1
adb push ca.crt /data/local/tmp/ca.crt
adb shell "su -c '
  cp /data/local/tmp/ca.crt /data/adb/modules/reqable-magisk/system/etc/security/cacerts/36e8d6a4.0
  chmod 644 /data/adb/modules/reqable-magisk/system/etc/security/cacerts/36e8d6a4.0
'"
# 重跑模块脚本让挂载生效，并确认 apex 信任库里出现该证书
adb shell "su -c 'sh /data/adb/modules/reqable-magisk/post-fs-data.sh'"
adb shell "su -c 'ls -l /apex/com.android.conscrypt/cacerts/36e8d6a4.0'"
```

### 4.3 启动 PC 端 MITM 服务器

```bash
cd "D:/work/2025-06-19(qiandao_spider)/_apk_analysis/_mitm"
python -I mitm_server.py
# 输出: listening on 0.0.0.0:9443, log=...\_mitm\captured.jsonl
```

确认手机能连到 PC 的 9443（若连不上，检查 Windows 防火墙入站规则 / PC 当前 IP）：

```bash
adb shell "echo x | nc -w 2 192.168.31.173 9443 >/dev/null 2>&1 && echo NC_OK || echo NC_FAIL"
```

### 4.4 手机端加 DNAT 规则

先确认千岛 uid（本机为 10192）：

```bash
adb shell "su -c 'stat -c %u /data/data/tech.echoing.kuril'"
```

添加规则（把千岛所有 443 出站流量改到 PC:9443）：

```bash
adb shell "su -c 'iptables -t nat -I OUTPUT -p tcp --dport 443 -m owner --uid-owner 10192 -j DNAT --to-destination 192.168.31.173:9443'"
adb shell "su -c 'iptables -t nat -S OUTPUT'"
```

> 最初先试了精确匹配 `-d 47.101.32.216` 的版本；后来放宽为「uid 10192 的所有 tcp/443」，避免千岛 `.cn` 域名解析到多个源站 IP 时漏抓。规则只影响千岛一个 App。
>
> 注意：DNAT 规则保存在内存里，**手机重启后自动消失**；PC 的 IP 变了要跟着改 `--to-destination`。

### 4.5 在 App 里触发并查看抓包

在手机上打开福袋/拍卖页面滑动几下，然后看 `_apk_analysis/_mitm/captured.jsonl`（每行一个 JSON，事件类型有 `tls_ok` / `request` / `response` / `handshake_err` / `forward_err`）：

```python
import json
for line in open(r"_apk_analysis/_mitm/captured.jsonl", encoding="utf-8"):
    e = json.loads(line)
    if e.get("phase") == "request":
        h = dict(e.get("headers") or [])
        if h.get("x-request-sign-type") == "RSA2":
            print(e["method"], e["path"][:100], h.get("x-request-sign", "")[:24])
```

本次（2026/12/17）共抓到约 1556 条请求，其中 18 条带 `x-request-sign-type: RSA2`，包括：

- `GET /now`
- `GET /c2c-web/v1/luckybag/list?limit=10&cursor=0&hostId=...&orderBy=updatedAt.desc&filterFollow=false&tagIds=1429578`
- `POST /c2c-web/v1/auctioneer/field/detail`
- `POST /c2c-web/v1/auctioneer/auctions/by-tags`
- `POST /c2c-web/v1/auctioneer/auction/recommend`
- `POST /c2c-web/v1/auctioneer/fields/by-tags`
- `POST /c2c-web/v1/auctioneer/shop/live-list`
- `POST /c2c-web/v1/common/query-config-by-entry`

抓包内容里有完整的 `x-request-sign`（Reqable 会打码 `authorization`/`cookie`，这里的自建 MITM **全量明文记录、不打码**），这批样本后来直接用于：确认 6.70.0 的新签名私钥（重签比对 `/now`、`luckybag/list`、POST 请求的签名）、确认 6.70.0 的请求头字段。

### 4.6 用完收尾

```bash
# 删除手机上的 DNAT 规则（立即生效；重启也会自动清）
adb shell "su -c 'iptables -t nat -D OUTPUT -p tcp --dport 443 -m owner --uid-owner 10192 -j DNAT --to-destination 192.168.31.173:9443'"
# 停止 PC 的 MITM 进程（Ctrl+C 或结束监听 9443 的 python 进程）
# 如不再需要信任自签 CA，删除模块目录里的 36e8d6a4.0 并重跑 post-fs-data.sh / 重启
adb shell "su -c 'rm -f /data/adb/modules/reqable-magisk/system/etc/security/cacerts/36e8d6a4.0'"
```

## 5. 关键脚本：`_mitm/mitm_server.py`

纯 Python 标准库实现（无第三方依赖），职责：监听 9443 → 解析 ClientHello 记 JA3 → TLS 解密 → 记录请求 → 转发真实站点 → 记录响应。

```python
# -*- coding: utf-8 -*-
"""本地 MITM（HTTP/1.1 over TLS）：拦截千岛 Flutter 页面绕开 VPN 的 *.qiandao.cn 流量。

捕获的请求以 JSON lines 追加写入 _mitm/captured.jsonl，并转发到真实主机。
"""
import json
import os
import socket
import ssl
import threading
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CERT = os.path.join(BASE, "leaf.crt")
KEY = os.path.join(BASE, "leaf.key")
LOG = os.path.join(BASE, "captured.jsonl")
LISTEN_PORT = 9443

_lock = threading.Lock()


def log_event(obj: dict) -> None:
    """把事件追加写入 captured.jsonl（线程安全）。

    Args:
        obj (dict): 要记录的事件。
    """
    with _lock:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_http_message(sock: socket.socket) -> tuple[bytes, bytes] | None:
    """从 socket 读一条 HTTP 请求。

    Args:
        sock (socket.socket): 已连接的 socket。

    Returns:
        tuple[bytes, bytes] | None: (head, body)；连接关闭返回 None。
    """
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(65536)
        if not chunk:
            return None
        buf += chunk
    head, rest = buf.split(b"\r\n\r\n", 1)
    headers = {}
    for line in head.split(b"\r\n")[1:]:
        if b":" in line:
            k, v = line.split(b":", 1)
            headers[k.strip().lower()] = v.strip()
    cl = int(headers.get(b"content-length", b"0") or b"0")
    body = rest
    while len(body) < cl:
        chunk = sock.recv(65536)
        if not chunk:
            break
        body += chunk
    return head, body[:cl] if cl else body


def parse_client_hello(data: bytes) -> dict:
    """解析 TLS ClientHello，提取 JA3 所需字段与 ALPN。

    Args:
        data (bytes): 从 socket peek 到的 TLS 记录起始字节。

    Returns:
        dict: 含 ja3_str/ja3_md5/alpn/record_len；解析失败返回空 dict。
    """
    import hashlib
    try:
        if len(data) < 5 or data[0] != 0x16:
            return {}
        rec_len = int.from_bytes(data[3:5], "big")
        if len(data) < 5 + rec_len:
            return {}  # 未读全
        body = data[5:5 + rec_len]
        if body[0] != 0x01:
            return {}
        p = 4  # type(1)+ver(2)+len(2) 后
        p += 2 + 32  # client_version + random
        sid_len = body[p]; p += 1 + sid_len
        cs_len = int.from_bytes(body[p:p + 2], "big"); p += 2
        ciphers = [int.from_bytes(body[p + i:p + i + 2], "big") for i in range(0, cs_len, 2)]
        p += cs_len
        comp_len = body[p]; p += 1 + comp_len
        ext_total = int.from_bytes(body[p:p + 2], "big"); p += 2
        exts, groups, ec_fmt, alpn = [], [], [], []
        end = p + ext_total
        while p + 4 <= end:
            et = int.from_bytes(body[p:p + 2], "big")
            el = int.from_bytes(body[p + 2:p + 4], "big")
            ed = body[p + 4:p + 4 + el]
            p += 4 + el
            exts.append(et)
            if et == 10 and len(ed) >= 2:  # supported_groups
                gl = int.from_bytes(ed[:2], "big")
                groups = [int.from_bytes(ed[2 + i:4 + i], "big") for i in range(0, gl, 2)]
            elif et == 11 and len(ed) >= 1:  # ec_point_formats
                ll = ed[0]
                ec_fmt = list(ed[1:1 + ll])
            elif et == 16 and len(ed) >= 2:  # ALPN
                q = 2
                while q < len(ed):
                    l = ed[q]; alpn.append(ed[q + 1:q + 1 + l].decode("ascii", "replace")); q += 1 + l
        ja3 = (
            "771," + "-".join(map(str, ciphers)) + "," + "-".join(map(str, exts))
            + "," + "-".join(map(str, groups)) + "," + "-".join(map(str, ec_fmt))
        )
        return {"ja3_str": ja3, "ja3_md5": hashlib.md5(ja3.encode()).hexdigest(),
                "alpn": alpn, "record_len": rec_len}
    except Exception as e:
        return {"parse_err": repr(e)}


def forward(method: str, host: str, path: str, headers: list[tuple[str, str]], body: bytes):
    """把请求转发到真实主机，返回 (status_line, resp_headers, resp_body)。

    Args:
        method (str): HTTP 方法。
        host (str): 目标主机（不含端口）。
        path (str): 请求路径（含 query）。
        headers (list[tuple[str, str]]): 请求头。
        body (bytes): 请求体。

    Returns:
        tuple[bytes, list[tuple[str, str]], bytes]: 响应三元组。
    """
    import http.client

    conn = http.client.HTTPSConnection(host, 443, timeout=20)
    conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    for k, v in headers:
        kl = k.lower()
        if kl in ("host", "connection", "proxy-connection", "accept-encoding", "content-length"):
            continue
        conn.putheader(k, v)
    conn.putheader("Host", host)
    if body:
        conn.putheader("Content-Length", str(len(body)))
    conn.endheaders()
    if body:
        conn.send(body)
    resp = conn.getresponse()
    resp_body = resp.read()
    resp_headers = resp.getheaders()
    status_line = f"HTTP/1.1 {resp.status} {resp.reason}".encode()
    conn.close()
    return status_line, resp_headers, resp_body


def handle_client(raw_sock: socket.socket, addr) -> None:
    """处理一条 TLS 连接。

    Args:
        raw_sock (socket.socket): 客户端 TCP 连接。
        addr: 客户端地址。
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, KEY)
    ctx.set_alpn_protocols(["http/1.1"])
    ch_info = {}
    try:
        peek = raw_sock.recv(16384, socket.MSG_PEEK)
        ch_info = parse_client_hello(peek)
    except Exception as e:
        ch_info = {"peek_err": repr(e)}
    try:
        sock = ctx.wrap_socket(raw_sock, server_side=True)
    except Exception as e:
        log_event({"ts": datetime.now().isoformat(), "phase": "handshake_err", "addr": str(addr), "err": repr(e)})
        try:
            raw_sock.close()
        except Exception:
            pass
        return
    log_event({"ts": datetime.now().isoformat(), "phase": "tls_ok", "addr": str(addr),
               "sni": getattr(sock, "server_hostname", None), **ch_info})
    try:
        while True:
            msg = read_http_message(sock)
            if msg is None:
                break
            head, body = msg
            lines = head.split(b"\r\n")
            parts = lines[0].decode(errors="replace").split(" ")
            method = parts[0] if parts else ""
            path = parts[1] if len(parts) > 1 else ""
            hdrs = []
            host = ""
            for line in lines[1:]:
                if b":" in line:
                    k, v = line.split(b":", 1)
                    k = k.decode(errors="replace").strip()
                    v = v.decode(errors="replace").strip()
                    hdrs.append((k, v))
                    if k.lower() == "host":
                        host = v
            log_event({
                "ts": datetime.now().isoformat(),
                "phase": "request",
                "method": method,
                "path": path,
                "headers": hdrs,
                "body": body.decode("utf-8", errors="replace"),
            })
            try:
                status_line, resp_headers, resp_body = forward(method, host or "api.qiandao.cn", path, hdrs, body)
                rj = {}
                try:
                    rj = json.loads(resp_body.decode("utf-8", "replace"))
                except Exception:
                    pass
                log_event({
                    "ts": datetime.now().isoformat(),
                    "phase": "response",
                    "status": status_line.decode(),
                    "code": rj.get("code"),
                    "message": rj.get("message") or rj.get("msg"),
                    "body_preview": resp_body[:600].decode("utf-8", "replace"),
                })
            except Exception as e:
                log_event({"ts": datetime.now().isoformat(), "phase": "forward_err", "err": repr(e)})
                sock.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                break
            out = status_line + b"\r\n"
            for k, v in resp_headers:
                kl = k.lower()
                if kl in ("transfer-encoding", "connection", "content-encoding", "content-length"):
                    continue
                out += f"{k}: {v}\r\n".encode()
            out += f"Content-Length: {len(resp_body)}\r\n".encode()
            out += b"Connection: close\r\n\r\n"
            out += resp_body
            sock.sendall(out)
            break
    except Exception as e:
        log_event({"ts": datetime.now().isoformat(), "phase": "conn_err", "err": repr(e)})
    finally:
        try:
            sock.close()
        except Exception:
            pass


def main() -> None:
    """启动监听 0.0.0.0:9443 的 MITM 服务。"""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", LISTEN_PORT))
    srv.listen(50)
    print(f"listening on 0.0.0.0:{LISTEN_PORT}, log={LOG}", flush=True)
    while True:
        raw, addr = srv.accept()
        threading.Thread(target=handle_client, args=(raw, addr), daemon=True).start()


if __name__ == "__main__":
    main()
```

## 6. 踩坑记录

1. **误以为「VPN 模式 + 系统证书」就能抓到一切**：Reqable VpnService 只抓进入 tun0 的流量；千岛福袋/拍卖页是 Flutter 页面（`EchoFlutterActivity`），它的 socket 用真实 IP `47.101.32.216:443` 走 wlan0 直连，根本不进 VPN。判断方法就是看 `/proc/net/tcp` 里该 uid 的目标 IP 是不是 198.18.x.x。
2. **`always_on_vpn_app` + `always_on_vpn_lockdown 1` 无效**：拦不住这个直连，测试后记得把这两个 secure 设置清回 `null`。
3. **DNAT 目标 IP 会变**：手机/PC 的局域网 IP 会变（期间手机从 `192.168.31.132` 换到过 `192.168.31.241`），`--to-destination` 要按 PC 当前 IP（`ipconfig` 看无线网卡）写；建议规则按 uid 全量 443，不要写死 `-d` 源站 IP。
4. **MITM 只协商 HTTP/1.1**：`ctx.set_alpn_protocols(["http/1.1"])`，Flutter 客户端会回落到 HTTP/1.1，所以服务端按 HTTP/1.1 解析即可（原生 OkHttp 的 HTTP/2 请求在这条路里不会走 MITM）。
5. **转发时去掉逐跳头**：转发请求时跳过 `host/connection/proxy-connection/accept-encoding/content-length`；回包时去掉 `transfer-encoding/connection/content-encoding/content-length` 再重算 `Content-Length`，否则客户端解析异常。
6. **行尾/编码**：手机端 shell 脚本若由 Windows 生成，注意用 `\n` 行尾；本方案命令均为单行 adb，无此问题。
7. **抓包窗口期间不要同时开着「精确 IP 版」和「全量版」两条 DNAT 规则**：会重复；只留一条。

## 7. 快速复用检查清单

1. `_mitm/` 下有 `ca.crt/ca.key/leaf.crt/leaf.key`（已生成，有效期到 2027/12/17；重新生成按 4.1）。
2. 手机 `/data/adb/modules/reqable-magisk/system/etc/security/cacerts/36e8d6a4.0` 存在，且 `/apex/com.android.conscrypt/cacerts/36e8d6a4.0` 可见。
3. PC：`python -I mitm_server.py` 在跑，9443 监听；手机 `nc` 能通。
4. 手机：`iptables -t nat -I OUTPUT -p tcp --dport 443 -m owner --uid-owner <千岛uid> -j DNAT --to-destination <PC IP>:9443`。
5. App 里进福袋/拍卖页滑动 → `captured.jsonl` 出现 `request` 事件。
6. 完事删 DNAT 规则。

## 8. 举一反三

- 任何「Reqable 只能抓到一部分接口」的场景：先别怀疑证书，先看目标 App uid 在 `/proc/net/tcp` 的真实连接目标——是 fake-IP（198.18.x.x，进了 VPN）还是真实公网 IP（绕过 VPN）；再用 `iptables ... -j REJECT` 反证，最后用 OUTPUT DNAT + 自建 MITM 兜底。
- 若 App 走的是 HTTP/2 或需要多次复用连接，可在 `mitm_server.py` 里换成支持 h2 的库（如 `hypercorn`/`h2`），或改用自签 CA + `mitmproxy`（`mitmproxy --listen-port 9443` 配 cert）同样配 DNAT 即可。
- 本文档所述抓包手段的合法用途限于自有账号的接口兼容性分析；请勿用于未授权的数据抓取。

## 9. 相关文件

| 路径 | 说明 |
|---|---|
| `_apk_analysis/_mitm/mitm_server.py` | 自建 MITM 服务端（本文第 5 节全文） |
| `_apk_analysis/_mitm/ca.crt` / `ca.key` | 自签 CA（CN=QD-Mitm-CA） |
| `_apk_analysis/_mitm/leaf.crt` / `leaf.key` / `san.cnf` | `*.qiandao.cn` / `*.qiandao.com` 服务器证书与 SAN 配置 |
| `_apk_analysis/_mitm/captured.jsonl` | 抓包记录（JSON lines） |
| `docs/千岛_过360检测与抓包打通记录_20261208.md` | 前置：过 360 检测 + Reqable VPN 抓包打通记录 |
