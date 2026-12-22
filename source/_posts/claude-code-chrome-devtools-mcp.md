---
title: Claude Code 用 chrome-devtools-mcp 控制已登录的 Chrome
date: 2026-12-22 14:17:32
updated: 2026-12-22 14:17:32
categories:
  - [AI Coding, Claude Code专区]
tags:
  - Claude Code
  - MCP
  - Chrome
  - 爬虫
description: 默认配置下 chrome-devtools-mcp 会新开一个没有登录状态的 Chrome。用 --autoConnect 可以直接控制现有的已登录浏览器，附配置命令、验证方法和两个坑。
---

做爬虫和接口逆向时，经常要操作一个已经登录好的网站。默认配置下，chrome-devtools-mcp 会自己新开一个独立的 Chrome，里面没有登录状态，等于每次都要重新登录。

想直接控制现有的 Chrome，要用 `--autoConnect`。它需要 Chrome 144+，我这边是 Chrome 159，可以直接用。

## 配置

先在现有的 Chrome 里打开 `chrome://inspect/#remote-debugging`，把 **Remote Debugging** 打开。

然后在 PowerShell 里（在 Claude Code 外面跑）重新添加 MCP：

```powershell
claude mcp remove chrome-devtools
claude mcp add --scope user chrome-devtools -- npx -y chrome-devtools-mcp@latest --autoConnect
claude mcp get chrome-devtools
```

第一句没装过会报错，忽略就行。用 `--scope user` 是为了所有项目都能用，不用每个文件夹配一遍。最后确认输出的 args 里有 `--autoConnect`。

## 验证连的是不是现有浏览器

重启 Claude Code，先用 `/mcp` 看 chrome-devtools 是不是 connected，然后对它说：

> 用 chrome-devtools 列出我现在打开的所有标签页

这时 Chrome 会弹权限框，点 **Allow**。如果它列出的正是当前开着的标签页，就说明连对了，已登录的网站可以直接操作：点按钮、填表单、看 Network 请求、读 Console、截图，都不用重新登录。

如果它新开了一个空白 Chrome，说明旧配置没删干净——本地 scope 的配置优先级比 user 高，会盖掉新加的。

## 两个坑

1. 网上很多教程教的 `--browser-url=http://127.0.0.1:9222`，现在基本连不上主力浏览器。Chrome 136+ 出于防 Cookie 窃取，默认配置目录下会直接忽略调试端口；必须用非默认目录启动，那就不是已登录的那个浏览器了。
2. `--autoConnect` 等于把整个浏览器的控制权交给 Claude Code，所有标签页、Cookie、接口返回它都能读。操作时别同时开着网银、邮箱这类敏感页面，用完可以把 Remote Debugging 关掉。

另外两个小提醒：要操作的已登录网站得在 Chrome 默认个人资料的窗口里；如果 `npx` 在 Windows 上起不来，把命令换成 `cmd /c npx -y chrome-devtools-mcp@latest --autoConnect` 再加一次。
