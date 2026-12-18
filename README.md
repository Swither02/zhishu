<p align="center"><img src="static/zhishu.svg" width="72" height="72" alt="知枢"></p>
<h1 align="center">知枢 · 个人外置大脑</h1>
<p align="center">手机随手存，电脑集中管。忘了原词，也能按意思找回笔记。</p>
<p align="center"><a href="#安装与启动">安装与启动</a> · <a href="#手机采集">手机采集</a> · <a href="#浏览器助手与待补全">浏览器助手</a> · <a href="#配置-ai">配置 AI</a> · <a href="使用说明.md">完整使用说明</a></p>

知枢是运行在 Windows 电脑上的个人知识库。可以收集知乎回答、微信公众号文章、截图和自己的经验，按标签整理，用自然语言搜索。**不配置 AI 密钥也能使用收藏、OCR、语义检索和自动分类。**

![知枢收藏页，按星标、类型和标签管理笔记](docs/library.png)

## 试试用自己的话找资料

1. 在「全部收藏」点「添加收藏」，保存一条笔记，例如「主机运行时自动断电。检查发现散热器积灰，清理风扇后恢复正常。」
2. 进入「知识问答」，输入「电脑上次突然关机，是怎么解决的？」，点击 **本地查找**。即使问题和笔记里的用词不一样，也可以找到相关摘录。
3. 如果已配置 DeepSeek，可以勾选摘录，点 **用所选资料回答**。点击回答中的编号查看原始收藏，再点「继续追问」。

![知识问答，点击来源编号查看原始收藏](docs/ask.png)

*以上截图来自独立演示库，使用虚构笔记和模拟模型回复。*

## 安装与启动

推荐使用 **Windows 10/11、64 位 Python 3.13 和 PowerShell**。请先安装 [Python](https://www.python.org/downloads/windows/)。安装依赖和下载模型时需要联网。

先用 Git 获取项目。没有 Git 也可以[下载 ZIP](https://github.com/Swither02/zhishu/archive/refs/heads/main.zip)，解压后在包含 `app.py` 的文件夹中打开 PowerShell，直接从第二步开始。

**第一步 · 获取代码**

```powershell
git clone https://github.com/Swither02/zhishu.git
Set-Location zhishu
```

**第二步 · 安装依赖和本地模型**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe install_model.py
```

最后一条命令会从 Hugging Face 下载并校验约 24 MB 的中文向量模型。模型存放在 `.models`，使用 CPU 运行。暂时无法下载时可先跳过，检索会退回关键词匹配，自动分类要等模型就绪。

**第三步 · 打开知枢**

双击 **启动知枢.bat**，或运行以下命令。

```powershell
.\.venv\Scripts\python.exe -X utf8 app.py
```

浏览器会打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。首次启动会创建空的本地数据库。使用时保留命令行窗口。关闭网页后服务仍会运行，双击同目录的 **关闭知枢.bat** 或选「偏好设置 → 退出知枢」即可停止。再次双击启动文件可恢复服务。

## 手机采集

**可同时配对一台安卓手机和一台 iPhone。** 首次设置和回家同步时，两端需要接入同一个可信局域网。外出时手机可离线保存，电脑可以关机。

| 手机 | 首次连接 | 日常采集 |
| --- | --- | --- |
| [安卓](使用说明.md#安卓首次设置) | 用 Chrome 打开采集页，选择「添加到主屏幕 → 安装」 | 在支持的设备上点「分享 → 知枢」接收文字、链接和图片，也可手动粘贴或选图 |
| [iPhone](使用说明.md#iphone-首次设置) | 用 Safari 打开采集页，点「分享 → 添加到主屏幕」 | 打开知枢粘贴链接、文字或添加照片 |

1. 电脑点「手机采集」，选择系统并开启局域网接收。按照页面提示安装本机证书，扫码下载的证书须先与电脑上的 SHA-256 指纹核对。请勿忽略证书警告或把接收端口映射到公网。
2. 扫第二个二维码，按上表安装。从主屏幕打开后输入一次性配对码，每台设备单独生成。看到「可离线使用」后，用飞行模式试存一条笔记。
3. 回家后启动电脑上的知枢，在手机点「同步到电脑」。电脑确认入库后，记录才会从手机移除。同步前请勿卸载应用或清理网站数据。

**安卓系统分享** 会直接存进待同步列表，默认「仅本地」，同步前可以逐条调整。能否出现在分享菜单取决于设备、浏览器的[安装方式](https://web.dev/learn/pwa/installation)和来源应用。若只生成快捷方式，请手动粘贴或选图。手机只可上传，无法浏览电脑资料。

离线保存和分享接收已在 Chromium 移动设备模拟环境中测试，尚未在安卓或 iPhone 真机验证。测试覆盖分享表单和图片传输，不覆盖操作系统的分享菜单注册。

<details>
<summary>查看安卓采集页和待同步列表（模拟设备，示例资料）</summary>
<p align="center"><img src="docs/android.png" width="330" alt="知枢安卓采集页，显示从分享菜单收到的链接、文字和两张图片"></p>
</details>

## 浏览器助手与待补全

手机传来的链接缺少正文时，在电脑点 **待补全 → 打开原文**。正常登录并展开有权阅读的回答，点击工具栏的知枢图标，核对预览后点 **补全原收藏**。原笔记、标签、星标和隐私设置都会保留。也可以直接在电脑收藏新网页。

1. 在电脑打开 `chrome://extensions` 或 `edge://extensions`，开启「开发者模式」。
2. 选择「加载已解压的扩展程序」，选中项目中的 [extension 文件夹](extension)，将知枢固定到工具栏。更新代码后在扩展管理页重新加载助手，并重启知枢。
3. 助手优先取选中文字。没有选区时尝试识别当前回答、公众号正文或普通文章。只有核对后点击保存才会写入。新建收藏默认「仅本地」。

不安装扩展也能用 **待补全 → 补全正文** 粘贴文字或截图，在电脑本地识别后保存。详见[匹配规则与常见问题](使用说明.md#浏览器助手与待补全)。

<details>
<summary>查看补全预览（模拟网页和演示库）</summary>

![知枢匹配到手机收藏后预览要补充的正文](docs/clip.png)

</details>

## 配置 AI

仅「问 AI」和「AI 回顾」需要 DeepSeek。知枢使用 DeepSeek 的 Anthropic 兼容接口。已有 `~/.claude/settings.json` 时，程序优先读取其中的 `env` 对象，请先检查它是否指向下表中的接口。没有该配置时，程序读取启动进程的环境变量。

| 变量 | 需要提供的内容 |
| --- | --- |
| `ANTHROPIC_BASE_URL` | `https://api.deepseek.com/anthropic` |
| `ANTHROPIC_MODEL` | 你的 DeepSeek 账号可用的模型 ID |
| `ANTHROPIC_AUTH_TOKEN` 或 `ANTHROPIC_API_KEY` | 个人 API 密钥，二选一 |

未使用上述 Claude 配置时，可先退出正在运行的知枢，再在项目目录用下面的 PowerShell 命令临时启动。密钥在提示后输入，不需要写进代码或命令历史。

```powershell
$env:ANTHROPIC_BASE_URL = 'https://api.deepseek.com/anthropic'
$env:ANTHROPIC_MODEL = Read-Host 'DeepSeek 模型 ID'
$secret = Read-Host 'DeepSeek API 密钥' -AsSecureString
$env:ANTHROPIC_AUTH_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
try {
    .\.venv\Scripts\python.exe -X utf8 app.py
} finally {
    Remove-Item Env:ANTHROPIC_AUTH_TOKEN
}
```

**自动回顾默认关闭。** 在「AI 回顾」可手动整理近 1、7 或 30 天的资料。要按时生成，请到「偏好设置」选择每天或每周日和运行时间。电脑关机或服务退出时任务暂停，下次启动会补做。AI 调用可能产生费用，重要结论请点击编号核对原文。

## 数据放在哪里

| 操作 | 处理方式 |
| --- | --- |
| 笔记、图片、标签、索引和回顾 | 存在本机 `data/library.db`，未加密 |
| 图片识别、本地查找、自动分类 | 使用 Windows OCR 和本地 BGE 模型，不向 AI 接口发送资料 |
| 保存知乎、公众号链接 | 电脑尝试访问原网站获取公开正文。遇到登录或验证时，可手动补充截图或摘录 |
| 浏览器助手 | 点击时读取当前网页标题、地址及选段或正文，在本机知枢中预览。不会导出网站 Cookie 或自动调用 AI |
| 问 AI | 发送问题及最多 6 条匹配收藏的标题、日期和摘录，追问会带上一个问题 |
| AI 回顾 | 发送符合范围的标题、标签、笔记、正文和图片识别文字，原始图片不发送 |

**敏感收藏请勾选「仅本地」**。这些资料仍可同步到电脑和本地搜索，会从后续 AI 问答和回顾中排除。此设置不加密数据，也不会阻止对原始网页的访问。请勿在问题本身写入敏感信息。

在「偏好设置 → 下载数据库备份」导出数据，更新程序或换电脑前请先备份。仓库只分发代码和演示素材，不含个人数据库、配对凭据、证书、API 密钥和模型权重。**请勿公开 `data/` 或数据库备份。**

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 找不到 `py` | 确认已安装 Python 3.13。如 `python --version` 显示 3.13，可改用 `python -m venv .venv` |
| 搜索只匹配原词 | 重新运行 `install_model.py`，确认两个文件均显示 `verified`。长文章首次建索引需要一些时间 |
| 图片没有识别出文字 | 检查 Windows 语言设置中是否安装了中文 OCR，或尝试更清晰的截图 |
| 手机连接失败 | 检查同一 Wi-Fi、访客网络隔离、VPN 和专用网络防火墙。手机 HTTPS 使用 TCP 8743，证书下载使用 TCP 8744 |
| 已配置密钥却无法问答 | 确认 Claude 配置中的 `env` 是否覆盖了环境变量，检查接口地址和模型 ID，再重启知枢 |

更多操作见 [使用说明](使用说明.md)，包括备份恢复、证书更新与离线同步排查。

## 开发与测试

后端使用 Python、Flask 和 SQLite。电脑端由 Waitress 提供服务，手机采集页由独立的 HTTPS 服务提供，离线数据存储在 IndexedDB。中文检索使用 [BGE-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) 的 [ONNX 量化版本](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/main/onnx)。

完成上述安装并下载模型后，在安装了 Google Chrome 和中文 OCR 的 Windows 电脑执行以下命令。测试使用临时数据库和模拟 AI 回复。手机测试需要可用的局域网地址，运行前请关闭正式服务的手机接收，避免占用相同端口。

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -X utf8 test_clip.py
.\.venv\Scripts\python.exe -X utf8 test_knowledge.py
.\.venv\Scripts\python.exe -X utf8 test_smoke.py
```
