# 《Suzerain》中立视角 R4 源码预览

适用 Steam Windows 4.0.0，Build ID **27088448**。此版本发布构建工具和审校译文，玩家从自己的正版游戏文件生成补丁。

## 包含内容

- 《中立视角》序章、试播和后续分支的 36,014 个对话与选项字段，以及 897 个日志、人物档案、百科、报告和节目决策等显示字段。
- 可还原的本地文本安装器，以及游戏版本、文件状态和 GitHub 更新提示。

构建产物是数据库文本补丁。地图贴图、原生界面和此前隔离副本中的外观与设置界面补丁仍在测试，未纳入这个公开预览。

## 直接安装

下载发布页里的 `Suzerain_4.0.0_R4_Source_Installer.zip`，完整解压。先关闭游戏，再双击 `安装汉化.bat`。需要 Python 3.10 或更新版本。程序会寻找 Steam 安装目录，在本机生成补丁，校验原文件并备份后安装。

生成的目录里有 `check-update.bat` 和 `restore.bat`，可用来查看更新或恢复原版。自动更新检查只显示新版和发布页地址。若安装前已用其他补丁替换过数据库，先用原安装器还原，再运行这一版。

## 核对压缩包

R4 原始 ZIP 的 SHA-256 是 `86815f28fe0b3d80989755f787a9716608ddfe73102f4245b04b40a6c8f537ef`。从其他地方收到压缩包时，可以在解压前用 PowerShell 核对。

```powershell
Get-FileHash -LiteralPath '.\Suzerain_4.0.0_R4_Source_Installer.zip' -Algorithm SHA256
```

也可使用从项目仓库取得的校验脚本，一次完成核对、解压和安装。先关闭游戏，指定一个新目录来保留安装器和还原文件。

```powershell
.\tools\v4_verify_archive.ps1 -ZipPath '.\Suzerain_4.0.0_R4_Source_Installer.zip' -ExtractTo '.\R4-verified' -Install
```

省略 `-Install` 可以只核对和解压。如果校验失败，脚本立即退出并清理自己创建的临时副本，游戏目录和原始 ZIP 不受影响。请从 [GitHub 发布页](https://github.com/PRC1978/Suzerain-zh-CN-Completion/releases/tag/v4.0.0-r4) 重新下载。

压缩包改名后仍能校验。重新压缩通常会改变压缩包的 SHA-256，即使解压后的文件没有变化。文件完全相同的转载也会通过校验。汉化可以在项目发布页免费下载，译文使用条件见 [许可说明](../NOTICE.md)。

## 手动构建

1. 在 Windows 准备 Steam 原版游戏目录以及 Python。此文本构建只需要 UnityPy，当前采用 `UnityPy==1.25.4`。

   ```powershell
   python -m pip install UnityPy==1.25.4
   python build_v4_preview.py --game "D:\SteamLibrary\steamapps\common\Suzerain" --out "out\Suzerain_CN_4.0.0_R4_Text"
   ```

2. 双击输出目录里的 `check-update.bat`。它会检查 Steam 游戏版本和补丁文件，再查询 GitHub 上同版本的汉化更新。自动查询只会显示提示和发布页地址；更新仍由玩家确认并按新版本说明执行。
3. 退出游戏，双击 `install.bat`。需要恢复时双击 `restore.bat`。请保留游戏目录下的 `_patch_backup`，其中有校验过的原文件。

可以用 `-GameRoot` 显式指定目录，例如 `check-update.bat -GameRoot "D:\SteamLibrary\steamapps\common\Suzerain" -Offline`。加 `-Offline` 只运行本地检查。Steam 更换 Build 后，等待对应的汉化适配。

## 作者、借用范围与原仓库

- 游戏原作和世界设定由 **Torpor Games** 创作。本项目为社区简体中文适配。
- 上游为 **UCAS-ZTC 与 Suzerain zh-CN Completion 贡献者**。本预览沿用上游的 Unity 资源处理工具、安装和备份思路、部分通用界面术语和地名。 [上游原仓库](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion)
- 基础汉化作者为百度贴吧用户 **虾饺面z**，**SweeneyJun** 维护 GitHub 稳定版镜像。4.0 的本地适配工作曾以旧补丁和补全项目为术语及兼容性参考。此公开预览提供 4.0 审校文本与构建代码。 [汉化原帖](https://tieba.baidu.com/p/10208533522) · [稳定版镜像](https://github.com/SweeneyJun/Suzerain-CN-Stable-SteamWin)
- 另对照过 **贴吧汉化 260708f1（3.1.0 V175）**和其地图选装包。上传范围为本预览的工具及审校数据，V175 仅用于辨认缺口，例如里齐亚的伊扎城邦地图。

工具代码适用 [MIT](../LICENSE)，项目授权的译文适用 [CC BY-NC-SA 4.0](../LICENSE-TRANSLATIONS.txt)。游戏和第三方补丁的许可范围见 [NOTICE](../NOTICE.md)。

## 验证范围

隔离副本已走完序章的一条路线、完成角色外观设置并进入试播。公开的文本构建会逐项校验源码指纹、格式和打包后的资源内容。后续剧情分支仍需继续实机抽查。
