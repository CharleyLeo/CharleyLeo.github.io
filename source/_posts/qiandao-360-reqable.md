---
title: 千岛 过 360 检测与抓包打通记录（2026/12/08）
date: 2026-12-24 09:41:00
updated: 2026-12-24 09:41:00
categories: 逆向
tags:
  - 抓包
  - Reqable
  - Android
  - 360加固
description: 千岛 App 在 root/Zygisk/LSPosed 环境下被 360 加固检测干净自杀的定位与解决，以及 Reqable 抓包解密全链路打通记录。
---

承接《千岛_刷机与抓包手册_20261130.md》。本篇记录 2026/12/08 当天如何让千岛在有 root / Zygisk / LSPosed 的环境下**不再闪退**，并把 **Reqable 抓包解密**全链路跑通。

## 1. 目标信息

- App：千岛 `tech.echoing.kuril`，v6.70.0 / versionCode 1300
- 加固：360 加固保 VIP（检测到异常环境会**干净自杀**：无 FATAL / 无崩溃日志，进程直接 died）
- 设备：一加6（enchilada）/ LineageOS 22.2（Android 15）/ SukiSU Ultra v3.0.0 内核态 root
- 目标：过检测 + 抓到千岛解密后的 HTTPS 明文请求

## 2. 问题现象

装了 ReZygisk + LSPosed 后，千岛一启动就被杀：

```
pidof tech.echoing.kuril        # 启动几秒后为空
dumpsys window | grep mCurrentFocus   # 焦点回到 launcher
logcat: Process tech.echoing.kuril (pid xxxx) has died: fg TOP   # 无 FATAL
```

对照：**只装 SukiSU 内核态 root（没 Zygisk / LSPosed）时，千岛能正常跑到登录页**。所以触发点在 Zygisk / LSPosed 这一层。

## 3. 根因：ReZygisk 的 ptrace 注入

逐项排查后定位到 **ReZygisk**：

- ReZygisk 是独立 Zygisk 实现，用 **ptrace 注入**把 Zygisk 挂进目标进程，特征进程是 `zygisk-ptrace64`。
- **ptrace 附加到目标进程**是最经典的 root / hook / 调试特征。360 VIP 只要读 `/proc/self/status` 的 `TracerPid`（非 0 即被 trace），或枚举 `/proc` 找 ptrace 守护进程，就能命中 → 干净退出。
- 验证：先 `pm disable-user just.trust.me.pro` 停掉 unpinning 模块，千岛**仍死** → 说明不是 unpinning 模块本身，而是整个 ReZygisk/Zygisk 注入环境被检测。

## 4. 解法：用 SukiSU 内置 Zygisk 替掉 ReZygisk

SukiSU Ultra 这一版自带 **内置 Zygisk（BuiltZygisk）**。在管理器「设置」里打开它后：

- SukiSU 自动**压制并卸载** ReZygisk（模块状态变为 `suppressed_by_builtin=true`、`remove=true`、`enabled=false`），重启即移除。
- 内置 Zygisk 走**内核 / zygote 集成**，不对千岛做 ptrace 附加 → `TracerPid` 特征消失。
- 重启后千岛稳定跑到 `LoginActivity`，15 秒不被杀 = 过检测。

补充要点：

- **Zygisk 只能留一个**。ReZygisk（外置）+ BuiltZygisk（内置）同时在，会抢 zygote、互相冲突，环境更可疑。既然内置的够用，就卸掉 ReZygisk。
- **LSPosed 也只留一个**。当时误装了经典版 `zygisk_lsposed`（v2.0.2 / 7668）和 Vector 版 `zygisk_vector` 两个，两个框架同时 hook zygote 会冲突；保留经典版（与另一台一加13 的环境一致），删掉 Vector。
- **千岛没加进 LSPosed 作用域**，所以装着 LSPosed 也不会被注入、不被 hook，能正常跑。无需把千岛加 KSU 黑名单（denylist）。

一句话总结：**把"ptrace 注入"那套（ReZygisk）换成"内核态内置 Zygisk"，检测特征就没了。**

## 5. 系统证书：Android 15 必须覆盖 APEX 信任库

Android 14+ 的系统 CA 信任库从 `/system/etc/security/cacerts` 搬到了 **APEX**：`/apex/com.android.conscrypt/cacerts`。**只改 /system 的老式"移动证书"模块在 A15 上无效**，app 走默认 TrustManager → conscrypt → 读 apex 库。

采用 **Reqable 官方 KSU 模块「Reqable Certificate Installer」v1.2**（模块 id `reqable-magisk`）：

- 用 tmpfs 同时覆盖 `/system/etc/security/cacerts` 和 `/apex/com.android.conscrypt/cacerts` 两个库，A15 兼容。
- 自带证书 `df7ede99.0` 就是 Reqable CA（PC 版和手机版**共用同一张**，有效期标注 Oct 30 2026）。
- cacerts 的 SELinux 上下文必须是 `u:object_r:system_security_cacerts_file:s0`（不是 `system_file`），官方模块已处理。库证书数从 142 → 143，多出来的就是 Reqable CA。
- 验证：

```bash
adb shell "su -c 'mount | grep cacerts'"     # 两个库都是 tmpfs 覆盖
adb shell "su -c 'ls /apex/com.android.conscrypt/cacerts/df7ede99.0'"   # CA 在库里
```

> 自建过一个 apex-aware 的 `movecert` 模块（种子同样是 df7ede99.0）用于验证原理，官方模块到位后已删除，避免两个模块抢挂载导致后装的 CA 被覆盖。

## 6. 抓包链路：Reqable 手机版 VPN + PC 版联通（不是 HTTP 代理）

**关键认知：千岛走 HTTP/2，部分流量走 QUIC/UDP。** `settings put global http_proxy` 只抓 TCP，UDP 直接绕过 → 用 HTTP 代理抓不到千岛（实测代理下 1500+ 条全是别的 app，千岛零条）。必须用 **VpnService 抓全量 IP 流量**。

链路：

- 手机装 **Reqable App**（`com.reqable.android`），走 **VpnService（NetBare）** 全量捕获。
- Reqable 手机版与 **PC 版 Reqable 联通**（手机版标题显示 `Windows 11 Pro / 192.168.31.173:9000`，状态「设备已连接」），流量转发到 PC 版。
- PC 侧用 **Reqable MCP** 读取解密数据，无需手动导出。

启动步骤（手机版）：

1. 开 Reqable App → 点右下橙色抓包按钮。
2. 依次确认：「允许VPN」→ 系统「网络连接请求 - 确定」→「通知权限 - 允许」。
3. tun0 起（`10.1.10.1`），`VPN CONNECTED: com.reqable.android`，即开始全量抓包。

PC 侧 MCP 用法：

- `capture_live_set_enabled(true)`：开实时抓包（tab id = `live`）。
- `capture_record_filter`：按 `qiandao` 关键字过滤出千岛请求。
- `capture_record_get_by_id`：取单条完整明文（request / response，含全部 header、body）。

**代理务必清空**（走 VPN 不走 HTTP 代理，否则双重路由）：

```bash
adb shell settings delete global http_proxy
adb shell settings delete global global_http_proxy_host
adb shell settings delete global global_http_proxy_port
```

> 历史坑（2026/12/03）：清代理时只 `settings put global http_proxy :0` 没删 host/port 键，残留导致两天后断网 + 千岛打不开。清代理一律用 `delete` 删键。

## 7. 验证结果：抓到解密的 HTTP/2 明文

过检测 + 证书 + VPN 三件齐活后，成功抓到千岛解密请求。样本（`POST api.qiandao.com/user-web/v1/ads/get-splash-preload`，协议 h2，响应 200）：

- `x-request-sign`：完整 RSA2 签名明文可见（**Reqable 只脱敏 `authorization` 和 `cookie`，签名不脱敏**）
- `x-request-timestamp`：13 位毫秒时间戳
- `x-request-sign-type: RSA2`、`x-request-sign-version: v1`、`x-request-package-sign-version: 0.0.3`
- `x-device-id: 3bed3198b8dd631e`（**新设备值，probe_api2.py 里硬编码的 `fbc87d023bf9ff1b` 需更新**）
- `user-agent: Kuril+/6.70.0 (Android 15)`、`x-request-version-code: 1300`、`x-request-package-id/x-client-package-id: 1006`、`referer: https://qiandao.cn`

> 若要看 `authorization` / `cookie` 真值，需在 Reqable 设置里关闭「数据脱敏（dataMasking）」。

## 8. 下一步（2026/12/09 继续）

1. 千岛微信登录 → 进福袋 tab 抓 `api.qiandao.cn/c2c-web/v1/luckybag/list`；进商品看成交抓 `spu-trading-history`（这两个是报 405 的目标接口）。
2. 把真机成功请求与 `_apk_analysis/probe_api2.py` 的 `build_headers` / `get_sign` 逐字段对比。
3. **重点假设：405「请求指纹风控」大概率是 TLS / HTTP2 指纹不匹配。** 真机走 h2 + Android 系统 TLS 指纹；probe 用 requests（HTTP/1.1 + Python TLS 指纹）。若 header 和 sign 都对齐后仍 405，基本可锁定指纹层。
   - 解法方向：`curl_cffi`（impersonate 浏览器/移动端 TLS 指纹）或 `httpx[http2]` + TLS 指纹伪装。
4. 修 `probe_api2.py`（device-id 等）后，批量更新 9 个 utils.py 到 v6.70.0 / 1300。

## 9. 举一反三

- **unpinning 模块能不能抓到某类流量，取决于它 hook 的覆盖面**；而**加固 app 检测的是"注入手法"**——ptrace 注入（ReZygisk / Xposed 老方案）最容易被 `TracerPid` 抓。优先用**内核态 / 无 ptrace** 的方案（SukiSU 内置 Zygisk）。
- 同一类"隐藏/过检测"问题，先做**减法**：把环境剥到"已知能跑"的最小集（纯内核 root），再逐个加回组件定位触发点，比盲目加 Shamiko / 反检测模块更快。
- Android 14+ 抓 HTTPS，证书一定要进 **APEX conscrypt** 库，不能只改 /system。
- 现代 app 多走 **HTTP/2 + QUIC**，抓包优先用 **VpnService 全量捕获**，别依赖系统 HTTP 代理。
- 服务端「请求指纹风控」不只看 header，还看 **TLS 指纹（JA3/JA4）和 HTTP2 指纹**——Python requests 的指纹和真机差异大，必要时用 `curl_cffi` 伪装。
