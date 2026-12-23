---
title: 爬虫工程师的 Claude Code Agent 套装
date: 2026-12-23 09:48:00
updated: 2026-12-23 09:48:00
sticky: 100
categories:
  - [AI Coding, Claude Code专区]
tags:
  - Claude Code
  - Agent
  - 逆向
  - 爬虫
description: 给 Claude Code 配的 4 个只读侦察型 subagent：抓包分析、Android 逆向、JS 逆向、小程序逆向。大文件进沙箱，主对话只收结构化报告，附完整定义文件下载。
---

> 创建日期：2026/06/22
> 最近更新：2026/12/22（修正 context-mode 工具名；补全速览表"主要工具"列）
> 前次更新：2026/07/17（精简至 4 个 agent；明确 agent 与 skill 的分工；补充 android-reverse-scout 的 IDA 判定规则）
> 安装位置：`%USERPROFILE%\.claude\agents\`（用户级，全局所有项目可用）
> 套装清单：4 个"大产物型"分身 Claude

---

## 一、为什么需要这些 Agent

### 痛点
平时做爬虫和逆向时，主 Claude（也就是和你直接对话的我）会遇到这些场景：

- 让我读混淆的 `main.js`（5w 行）→ **一次性吃掉主对话窗口**，后续对话变迟钝
- 让我看 jadx 反编译目录（几千个类）→ **同上**
- 让我翻 `app-service.js`（5MB+）→ **同上**
- 让我从 50MB 的 HAR 里找业务接口 → **同上**

### 解决方案
派一个**独立的 Claude 分身**进沙箱里翻 / 看 / 审，它做完只回一份**结构化报告**——大文件原文不进主对话。

```
主对话（我和你）              Agent 分身（独立沙箱）
─────────────              ───────────────────
你说: 找 sign 在哪      →   接到任务
我:  派 js-reverse-scout   ↓
                          自己跑 grep / 断点 / MCP 工具
                          自己读 5w 行 JS
                          ↓
你看到: 一份报告 ←──────── 返回"sign 在 main.js:12847"
                          （5w 行原文留在沙箱里）
```

### 为什么砍到只剩 4 个？
原本有 6 个 agent，2026/07/17 精简掉了 `antibot-analyzer`（反爬体检）和 `crawler-reviewer`（代码审查）。原因：

- 这两个任务是**方法论型 + 需要来回讨论**的，产物本身不大（一个网站首屏、一份自己的代码），派进沙箱反而**失去边聊边调整的能力**
- 一句"review 一下"或"帮我看看这个站难度"，主 Claude 在主对话里直接干更顺手，还能随时追问
- 留下来的 4 个都是**面对超大产物**（几千文件 / 几万行 / 几十 MB）的场景——这才是 agent 的护城河

---

## 二、四个 Agent 速览

| Agent | 干什么 | 典型场景 | 主要工具 |
|---|---|---|---|
| **js-reverse-scout** | JS 逆向定位 | 找 sign / X-s / token 生成位置；分析混淆 bundle；浏览器断点追踪 | chrome-devtools MCP、js-reverse MCP、context-mode、Grep |
| **android-reverse-scout** | Android 逆向定位 | 找 OkHttp 拦截器、加密入口、JNI 入口；判断加壳；给 Frida hook 点 | jadx MCP、ida-pro-mcp、context-mode、Grep |
| **miniapp-scout** | 小程序逆向定位 | 解包后找 token / 签名 / wx.request 拦截；分析 app-service.js | Grep、context-mode、filesystem MCP、context7 |
| **packet-detective** | 抓包大海捞针 | HAR/Charles 大文件分析；找业务接口；识别签名 | context-mode（**必须**，文件大）、Glob |

### 共同特性

- **只读**：禁止 Edit/Write，不会改你的文件
- **结构化输出**：固定模板返回，便于主 Claude 直接消费
- **承认盲区**：每份报告强制列"我没看的地方"，避免误以为已经看全
- **不贴大段代码 / 不写实现代码**：返回函数名 + 行号 + 一句话说明；只给方向不给代码
- **都跑 Opus**：逆向场景判断成本高，不降智

---

## 三、四个 Agent 各自的详细介绍

### 1️⃣ js-reverse-scout — JS 逆向只读侦察兵

**派它干什么**
- 在线动态分析：用 chrome-devtools MCP 开浏览器、设断点、看调用栈
- 静态分析：在混淆 JS bundle 里 grep 加密入口、追调用链
- 区分**加密原语**（CryptoJS.MD5）vs **业务签名入口**（t.sign）

**触发关键词**
"找 sign 怎么生成"、"看 X-s 入口"、"分析这个混淆 JS"、"main.js 里 xxx 函数在哪"

**报告里有什么**
关键发现表 / 调用链 / 关键依赖（key/salt/ts）/ 反爬反调试观察 / 盲区

**什么时候**别**用**
- 已经知道签名在哪行了，只是想看实现 → 直接 Read
- 一个 100 行的小 JS → 直接 Read
- 要你给 Python 还原代码 → 这是主对话的活

---

### 2️⃣ android-reverse-scout — Android 逆向只读侦察兵

**派它干什么**
- jadx 反编译产物里搜：OkHttp 拦截器、加密函数、JNI 入口
- 判断加壳（腾讯乐固 / 360 / 爱加密 / 梆梆 / 娜迦）
- 识别混淆程度和 native 占比
- 给 Frida hook 点候选

**触发关键词**
"这个 apk 签名在哪算的"、"找 OkHttp 拦截器"、"so 里有没有 JNI 入口"、"给个 Frida hook 点"

**报告里有什么**
保护强度速览 / 关键发现表 / 调用链（含 Java→Native 跳转）/ Frida hook 点候选 / IDA 关注点 / 盲区

**2026/07/17 增强**
- **IDA 值不值得上的判定规则**：先用 `survey_binary` 看目标 so 的函数分布——巨型函数（>10KB）多 = 控制流平坦化 → 别推 IDA，改推 Frida；字符串全加密 = 静态搜无用 → 改推 `jni_method_trace.js`；目标 so 未定位 → 也不急着开 IDA
- **与 `android-reverse-engineering` skill 的分工**：从 apk 开始的完整流程（装 jadx、跑 decompile、写 Frida 脚本、签名还原）走 skill；已有反编译产物只想快速定位关键点走这个 agent

**什么时候**别**用**
- 要写完整的 Frida 脚本 → 它只给点，脚本主 Claude 写
- 你的 APK 还没解包 → 先走 `android-reverse-engineering` skill 解包，再派它

---

### 3️⃣ miniapp-scout — 小程序逆向只读侦察兵

**派它干什么**
- 解包后的目录里找：登录态/Token 处理、wx.request 拦截、请求签名、加密
- 摸清打包方式（webpack vs 微信原生 vs 二次混淆）
- 处理大 `app-service.js`（用 context-mode 不进主对话）
- 处理分包

**触发关键词**
"这个小程序登录怎么走的"、"找 token 怎么存的"、"看小程序的请求签名"

**报告里有什么**
项目结构速览 / 配置信息（AppID/host/storage key）/ 关键发现表 / 调用链 / 关键 secret 等 / 盲区

**什么时候**别**用**
- 小程序源码没有解包 → 你先用 wxappUnpacker 之类工具解包
- 只想看 app.json → 直接 Read

---

### 4️⃣ packet-detective — 抓包数据侦探

**派它干什么**
- HAR / Charles 导出 / mitmproxy 日志大文件分析
- 过滤噪音（静态资源、统计、广告），从几千条请求里挑出业务核心
- 识别加密字段（长度/特征/推测算法）
- 找出 token 流转链
- 找参数规律（每次变 vs 不变 vs 按规则变）

**触发关键词**
"这个 har 太大了找关键接口"、"从这堆抓包里找登录"、"分析这个抓包"、"找 token 怎么传的"

**报告里有什么**
文件概况 / 过滤漏斗（量化）/ 域名分布 / 鉴权链 / 核心业务接口 top 10 / 加密字段表 / 参数规律 / token 流转图 / 盲区

**关键特性**
HAR 文件**禁止 Read 直接读**，强制走 `mcp__plugin_context-mode_context-mode__ctx_execute`（传 `file` 参数），原文留沙箱

**什么时候**别**用**
- 抓包只有 10 条请求 → 主 Claude 自己看就行
- 要它写爬虫代码 → 只交报告

---

## 四、怎么触发这些 Agent

### 方式 1：自动触发（推荐）

直接像平时一样说需求，**不需要点名**，我会根据 description 判断要不要派：

```
你: 看一下小红书 PC 站的 X-s 是怎么生成的
我: → 自动派 js-reverse-scout

你: 这个 har 文件 30MB，找一下登录接口
我: → 自动派 packet-detective

你: 这个小程序解包了，登录怎么走
我: → 自动派 miniapp-scout

你: 这个 apk 的签名在哪算的
我: → 自动派 android-reverse-scout
```

### 方式 2：强制指定

```
你: 用 js-reverse-scout 去看这个 main.js 里的加密入口
你: 派一个 packet-detective 分身去翻 D:/dump/xxx.har
```

只要消息里出现 agent 名字，我必派。

### 方式 3：并行派多个 / 串行派接力

```
# 并行：同时看三个 bundle
你: 同时看 A/B/C 三站的加密入口
我: → 一次性派 3 个 js-reverse-scout

# 串行：一个 agent 的报告决定下一个怎么派
你: 先分析这份 HAR，然后逆向签名
我: → 先派 packet-detective
我: → 拿到报告说签名叫 X-Bogus
我: → 再派 android-reverse-scout 或 js-reverse-scout 定位签名入口
```

---

## 五、典型工作流

### 工作流 A：从零开始干一个新站

```
1. 你: "做个 xxx.com 的爬虫"
2. 我（在主对话）: 打开浏览器摸一遍反爬（不用派 agent，产物不大）
3. 我: 报告"L3 难度，有自研 X-Sign 签名，Cloudflare 基础版"
4. 我: 派 js-reverse-scout 找签名入口
5. 报告: X-Sign 在 main.js:12847，HmacSHA256 算法
6. 我: 直接写 Python 还原 + 用 requests + parsel 起爬虫
```

### 工作流 B：APP 抓包 + 逆向

```
1. 你: "我抓了 xxx.app 的 HAR，看看怎么爬"
2. 我: 派 packet-detective 分析 HAR
3. 报告: 业务接口 12 个，签名是 X-Bogus（28 字节 base64）
4. 你: "解包了 apk 在 D:/apk-dump"
5. 我: 派 android-reverse-scout 找 X-Bogus 生成
6. 报告: Java 层 calcBogus 调 native_sign in libsec.so
7. 我: 告诉你"建议先 Frida hook calcBogus 拿样本"
8. 你: "走"
9. 我: 写 Frida 脚本（agent 已给 hook 点）
```

如果 apk **还没解包**：走 `android-reverse-engineering` skill 先解包，再派 android-reverse-scout。

### 工作流 C：小程序快速摸底

```
1. 你: "这个微信小程序解包了，登录怎么走"
2. 我: 派 miniapp-scout
3. 报告: wx.login → /api/auth/login，token 存 storage，签名 md5(params+secret+ts)
4. 我: 直接 Python 还原（无 native，纯 JS 逻辑）
```

---

## 六、什么时候**不**该用 Agent

| 场景 | 为什么不用 |
|---|---|
| 调试一个具体报错 / 改一行代码 | 信息量小，直接 Edit 更快 |
| 边讨论边改方案 | Agent 是分身，看不到中间过程，无法协作 |
| 写新爬虫 / 实现还原代码 | 产出代码的活，不是搜索定位 |
| 跑个 curl / 看一个接口响应 | 杀鸡用牛刀 |
| 已经知道在哪行，只是想看实现 | 直接 Read |
| 小文件 / 小项目（< 500 行） | 主对话直接处理更快 |
| **review 自己写的代码** | 主 Claude 直接看，能跟你商量整改顺序 |
| **摸一个新站的反爬** | 主 Claude 边开浏览器边跟你聊更灵活 |

**一条判断口诀**：
> 「**要读的东西很大** / **要并行** / **要从噪音里挑信号**」→ 派 agent
> 「**要协作** / **要来回讨论** / **小范围确认**」→ 主 Claude 自己来

---

## 七、和 MCP / Skill 的关系

```
┌──────────────────────────────────────────────────┐
│  主对话（你和我）                                  │
│                                                  │
│  • 我使用 MCP 工具：chrome-devtools / jadx / ...   │
│  • Skill 注入方法论（关键词触发，自动）            │
│  • 派 Agent 做大块只读分析（任务触发，自动）       │
│                                                  │
│   ┌────────────┐ ┌────────────┐ ┌────────────┐   │
│   │ Agent A    │ │ Agent B    │ │ Agent C    │   │
│   │ 也能用 MCP │ │ 也能用 MCP │ │ 也能用 MCP │   │
│   │ 也被 Skill │ │ 也被 Skill │ │ 也被 Skill │   │
│   │ 触发       │ │ 触发       │ │ 触发       │   │
│   └────────────┘ └────────────┘ └────────────┘   │
└──────────────────────────────────────────────────┘
```

**三者叠加，不互斥**：
- **MCP** = 给我（和 agent）**多了能干的事**（操作浏览器、调用 jadx）
- **Skill** = 给我（和 agent）**多了脑子里的 SOP**（怎么干）
- **Agent** = 给我**多了几双手**（分身去干，结果汇总回来）

### Skill 能替代 Agent 吗？不能

可能会想："我装了 skill 是不是就不用 agent 了？"——不行，原因是**运行位置不同**：

| 维度 | Skill | Agent |
|---|---|---|
| 运行位置 | **主 Claude 的当前对话** | **独立子对话**，主对话看不见过程 |
| 上下文占用 | Skill 内容 + 执行过程**全进主对话** | 只有最终报告进主对话 |
| 定位 | "怎么做 X" 的方法论 | "替我做 X，只把结论带回来" |

装了再多 skill，一旦执行都是**主 Claude 亲自跑**——读的每个文件、grep 的每次结果都进您的对话。爬虫/逆向面对大产物时这个成本很致命。所以 **skill 和 agent 是叠加，不是替代**。

### 特别提示：`android-reverse-scout` 和 `android-reverse-engineering` skill

这是唯一容易混淆的一对，分工规则：

| 场景 | 走谁 |
|---|---|
| 从 apk / xapk 从头开始（装 jadx、跑 decompile、解包） | skill |
| 需要写 Frida 脚本 / SSL unpinning / 抓包配置 | skill |
| 需要签名还原 / unidbg / Python 复现算法 | skill |
| **已有 jadx 反编译产物**，只想快速定位签名/拦截器/JNI 入口 | agent |

一句话：**skill 是「造船的」，agent 是「船上的望远镜」**。

---

## 八、迭代和定制

### 改 agent 的行为
直接编辑文件即可，**不需要重启**，下次对话立即生效：
```
%USERPROFILE%\.claude\agents\
├── js-reverse-scout.md
├── android-reverse-scout.md
├── miniapp-scout.md
└── packet-detective.md
```

### 让某个 agent 更容易被自动触发
修改 frontmatter 的 `description` 字段，加入更多关键词和场景描述。
描述里出现的关键词越贴合你平时的说话方式，自动触发率越高。

### 禁用某个 agent
两种办法：
1. 删除对应文件
2. 把文件名前加 `.disabled_` 之类前缀（更安全，方便恢复）

### 新增 agent
直接告诉我"做个 xxx agent"，我会按这套风格写。

**新增前先问自己**：这个任务**产物大不大**？**要不要跟你来回讨论**？如果产物不大且需要讨论，别做成 agent——做成 skill 或者干脆写进 CLAUDE.md 更好。

---

## 九、常见问题

### Q1: Agent 拿到的报告我看不到中间过程，怎么知道它是不是瞎编的？
A: 看报告里的**盲区**和**关键发现的具体位置**（文件:行号）。
如果觉得不放心，可以让我直接 Read 它说的那个位置确认。
另外每份 agent 都硬性要求"不准猜，没确认就放盲区"——这是写在系统提示里的强约束。

### Q2: Agent 用的还是 Opus 吗？会不会变蠢？
A: 四个 agent 都指定 `model: opus`（在 frontmatter 里），不会降智。
推理强度（effort）**没有硬锁**，会跟着主对话的设置走——你切 xhigh 它就 xhigh，你切 max 它就 max。逆向时建议 xhigh，常规审查 high 够用。

### Q3: 四个 agent 会不会有职责重叠？我说一句话它派谁？
A: 按产物类型区分即可：
- **JS bundle / 网页** → js-reverse-scout
- **APK / 反编译目录** → android-reverse-scout
- **小程序解包目录** → miniapp-scout
- **HAR / 抓包文件** → packet-detective

如果我犹豫，会主动问你"派 A 还是 B"。也可以直接指定 agent 名字让我无脑派。

### Q4: 派多个 agent 会不会很贵？
A: 实测：
- 单个 agent：几万 ~ 几十万 token，但**全在沙箱里**，不进你的主对话
- 关键收益：你的主对话窗口几乎不消耗，能撑更久的对话
- 综合算账：贵一点点 token，换更长对话寿命 + 并行加速，对生产力是赚的

### Q5: 报告太长我看着累？
A: 我会基于 agent 的报告**再总结一次**给你，只把行动项告诉你。报告全文在我手上备查。
如果你想看原始报告，可以说"给我看完整 agent 报告"。

### Q6: agent 之间能互相调用吗？
A: **不能**。一个 agent 是一次性沙箱，结束就销毁。但**主 Claude 可以串行派**：先派 A 拿报告 → 根据报告再派 B，相当于"主 Claude 当指挥官"。

### Q7: 以前的 antibot-analyzer / crawler-reviewer 呢？
A: 2026/07/17 砍掉了。这两个任务是方法论型 + 需要跟你来回讨论，做成 agent 反而失去协作能力。以后：
- 想 review 代码 → 直接跟主 Claude 说"帮我看下这份代码"
- 想摸一个新站的反爬 → 直接跟主 Claude 说"帮我看下 xxx.com 的反爬"
主 Claude 会开浏览器/读代码边看边跟你讨论，比 agent 更顺。

---

## 十、快速参考卡

### 触发场景速查

| 你想干 | 怎么说 | 派谁 |
|---|---|---|
| 找 JS 加密入口 | "看看 xxx 的 sign 怎么生成" | js-reverse-scout |
| 找 APP 签名 | "这个 apk 的签名在哪算的" | android-reverse-scout |
| 找小程序 token | "这个小程序登录态怎么存的" | miniapp-scout |
| 大 HAR 分析 | "这 har 50MB，挑业务接口" | packet-detective |
| 并行多任务 | "同时做 X 和 Y" | 一次派多个 |
| 强制指定 | 消息里写 agent 名 | 指定那个 |

### 文件位置

```
%USERPROFILE%\.claude\agents\
├── js-reverse-scout.md          (JS 逆向定位)
├── android-reverse-scout.md     (Android 逆向定位)
├── miniapp-scout.md             (小程序逆向定位)
└── packet-detective.md          (抓包分析)
```

### 不该用 Agent 的信号

- 任务只涉及小范围、几十行
- 需要边讨论边改代码
- 已经定位过，只是要看实现
- 写新代码 / 还原算法
- 单文件小项目
- **review 代码 / 摸新站反爬**（跟主 Claude 直接聊更顺）

### 推荐协同链路

```
主 Claude（在主对话摸反爬 / 开浏览器 / 讨论方案）
   ↓
[js-reverse-scout | android-reverse-scout | miniapp-scout] (定位)
   ↓
主 Claude (写代码)
```

```
packet-detective (抓包分析)
   ↓
对应的 reverse-scout (定位加密)
   ↓
主 Claude (实现)
```

如果是 Android 且**还没解包**：先走 `android-reverse-engineering` skill 解包，再进上面链路。

---

> **接下来**：4 个 agent 都已就位，直接用。哪个用起来不顺手或者觉得描述不够准，告诉我我帮你迭代。
## Agent 定义文件（原文备份，可直接下载使用）

下面四个文件是套装里每个 agent 的完整定义，原文未改动。下载后放进 `%USERPROFILE%\.claude\agents\` 即可使用：

- [packet-detective.md](/files/agents/packet-detective.md) — 抓包数据分析侦探
- [android-reverse-scout.md](/files/agents/android-reverse-scout.md) — Android 逆向只读侦察兵
- [js-reverse-scout.md](/files/agents/js-reverse-scout.md) — JS 逆向只读侦察兵
- [miniapp-scout.md](/files/agents/miniapp-scout.md) — 小程序逆向只读侦察兵

### 一键装回本机（Windows PowerShell）

换电脑或重装时，不用逐个下载，PowerShell 里跑这一段，四个文件直接落到 `%USERPROFILE%\.claude\agents\`：

```powershell
$dir = "$env:USERPROFILE\.claude\agents"
New-Item -ItemType Directory -Force $dir | Out-Null
'packet-detective','android-reverse-scout','js-reverse-scout','miniapp-scout' | ForEach-Object {
  Invoke-WebRequest "https://charleyleo.github.io/files/agents/$_.md" -OutFile "$dir\$_.md"
}
Get-ChildItem $dir -Filter *.md | Select-Object Name, Length
```

注意：同名文件会被直接覆盖，本机改过的话先备份再跑。装完重启 Claude Code，`/agents` 里能看到四个就对了。
