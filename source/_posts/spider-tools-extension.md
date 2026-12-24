---
title: 爬虫工具库：我自用的 Chrome 扩展（CURL 转代码、JSON 格式化）
date: 2026-12-24 15:29:00
updated: 2026-12-24 15:29:00
categories: 工具
tags:
  - Chrome 扩展
  - 爬虫
  - 工具
description: 自用的 Chrome 扩展「爬虫工具库」v1.0.0：CURL 转 requests / feapder、JSON 树形格式化、Header/Cookie 格式化、URL 工具与对比。纯前端本地运行，无网络请求，附 zip 下载和开发者模式安装说明。
---

平时抓包调试，最烦的是在几个在线工具之间来回切：CURL 转代码一个站、JSON 格式化一个站、Header 整理又一个站。粘来粘去不说，把带 Cookie 的请求贴到在线工具里，心里总有点不踏实。

所以我自己写了个 Chrome 扩展，把这些小工具装进一个页面。点扩展图标在新标签页打开，左侧边栏切换工具。**所有工具纯前端本地运行，不发起任何网络请求，数据不外传**，`manifest.json` 里连权限都没申请。

## 下载

[下载 spider-tools-extension-v1.0.0.zip](/files/spider-tools-extension-v1.0.0.zip)（约 33KB）

## 安装（开发者模式加载）

这个扩展没有上架 Chrome 应用商店，用开发者模式加载未打包的扩展：

1. 下载上面的 zip，解压，得到 `spider-tools-extension` 文件夹
2. Chrome 地址栏打开 `chrome://extensions/`
3. 右上角开启「开发者模式」
4. 点「加载已解压的扩展程序」，选择解压出来的 `spider-tools-extension` 文件夹
5. 点击浏览器工具栏的扩展图标，自动在新标签页打开工具库

> Chrome 每次重启可能会提示「请停用以开发者模式运行的扩展程序」，点叉掉即可，不影响使用。改了代码后在 `chrome://extensions/` 点扩展的刷新图标，再重新打开标签页生效。

## 功能清单

### CURL 转换

抓包复制出来的 CURL 命令粘进去，同时生成 **requests** 和 **feapder** 两种代码，右侧双 Tab 切换。粘贴即自动转换，不用点按钮。

- 支持 `-X` 方法、`-H` headers、`-d/--data-raw/--data-binary` body、`--data-urlencode`、`-F` form、`-u` Basic Auth、`-k` 跳过 SSL、`-L` 重定向、`-b` cookies、`--proxy`、`-m` 超时、`-A` UA
- 支持 Windows `^` 续行与 Unix `\` 续行，也支持 bash 的 `$'...'` ANSI-C 引用
- body 自动识别类型：JSON → `json=`，form-urlencoded → `data=`（dict），其他 → `data=`（原文）
- 可选跳过 Content-Length / Connection、禁止重定向、使用 Session
- 输出代码带 Python 语法高亮，复制时为纯文本

### JSON 格式化

- 树形渲染、语法高亮、折叠展开，点方框图标折叠
- 工具栏：搜索（上一个/下一个）、全屏、折叠/展开、按层级展开、去除转义、按 Key 排序、复制压缩/格式化 JSON
- 点击节点弹出「复制路径 ｜ 复制节点」，路径是 Python 括号风格 `["data"]["items"][0]["key"]`，可直接贴进代码
- 输入兼容标准 JSON、Python dict（`True/False/None` 自动转换）、含 JSON 的文本（自动提取）

### 其他格式化与小工具

- **Header 格式化**：key: value 对齐，兼容浏览器 Network 面板复制格式
- **Cookie 格式化**：`key=value; ...` → 对齐的 key = value
- **Dict 格式化**：Python dict → 合法 JSON
- **URL 参数提取**：拆解协议/域名/端口/路径/query 参数
- **URL 编码 / 解码**
- **JSON 对比 / 文本对比**：行级 diff，高亮增删
- **字符串差集**：A−B 与 B−A 双向差集，每行一项

除 CURL 外所有工具都是输入即自动转换，对比类工具 A/B 任一变化自动重算。左右分栏的分割线可拖动，`Ctrl+Enter` 手动触发转换，复制按钮带「已复制✓」反馈。

## 文件结构

```
spider-tools-extension/
├── manifest.json       # MV3 清单（点图标开新标签页，无 popup）
├── background.js       # service worker，监听图标点击 → 打开 app.html
├── app.html            # 主页面（侧边栏导航 + 全部工具面板 + 样式）
├── app.js              # 导航切换、各工具事件绑定、自动转换、分割线拖动
├── parser.js           # CURL 命令解析器（tokenizer + 结构化解析）
├── generator.js        # requests / feapder 代码生成器
├── highlight.js        # 轻量 Python 语法高亮
├── json-viewer.js      # 交互式 JSON 树渲染器
├── tools.js            # Header/Cookie/格式化、URL、Diff 等工具实现
├── gen_icons.py        # 图标生成脚本（纯标准库）
└── icons/              # 16/48/128 三种尺寸图标
```

整个扩展就是原生 HTML/CSS/JS，没有构建步骤，改完刷新就能用。`highlight.js` 是轻量高亮，只覆盖生成代码的常见 token，不是通用 Python 解析器，这点先说清楚。

自用工具，功能都是按我自己的工作流长的，需要的拿去用。
