# Suzerain 4.0 简体中文补丁

汉化 0.5.10 适用于 Windows Steam 4.0.0，Build ID **27088448**，游戏内显示 Build 215。

## 安装与还原

1. 退出游戏，下载并双击 [Suzerain-Zh-CN.cmd](https://github.com/PRC1978/Suzerain-zh-CN/releases/download/v0.5.10/Suzerain-Zh-CN.cmd)。
2. 输入 `1` 安装或更新。程序从 GitHub 获取适配当前 Steam Build 的最新正式版源码，用本机游戏文件生成汉化，校验并备份后安装。需要联网和 Python 3.10 或更新版本。
3. 输入 `2` 还原 Steam 原版，可以离线运行。安装器会确认原版备份的哈希，再把现有文件保存到 `_patch_backup\before_restore_*` 后还原。
4. 输入 `3` 直接退出。
5. 输入 `4` 安装或更新，优先用 GHFast 下载源码。线路失败时切回 GitHub 直连。每个文件根据 GitHub 发布提交校验后才会用于构建。

已装旧版的玩家可以用安装器更新。安装器会显示下载和本地构建进度。如果提示游戏文件校验失败，先用新版安装器选 `2` 还原，再选 `1` 或 `4` 安装。缺少校验通过的原版备份时，可以在 Steam 验证游戏文件完整性。

当前版本包含《中立视角》对白与资料校订、收藏和设置等界面补译，以及恢复的索德兰和里齐亚文本。本机构建将地名增补应用到 53 份原版地图资源，并校验生成后的文件。旧《里齐亚》存档未作兼容验证。

## 手动构建

```powershell
python -m pip install UnityPy==1.25.4 pefile==2024.8.26
python build_v4_preview.py --game 'D:\SteamLibrary\steamapps\common\Suzerain' --out 'out\Suzerain_CN_0.5.10'
```

需要指定路径时可运行 `install.bat -GameRoot 'D:\SteamLibrary\steamapps\common\Suzerain'`。加 `-Offline` 可跳过在线检查。

## 作者与来源

- 游戏原作和世界设定由 **Torpor Games** 创作。
- 上游由 **UCAS-ZTC 与 Suzerain zh-CN Completion 贡献者**维护。这次沿用了上游资源处理工具、校验和备份做法及部分人名、地名与界面术语。 [上游原仓库](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion)
- 基础汉化作者为百度贴吧用户 **虾饺面z**，**SweeneyJun** 维护 GitHub 稳定版镜像。旧汉化和贴吧 260708f1（3.1.0 V175）地图选装包用于术语与漏译对照。 [汉化原帖](https://tieba.baidu.com/p/10208533522) · [稳定版镜像](https://github.com/SweeneyJun/Suzerain-CN-Stable-SteamWin)

工具代码采用 [MIT](../LICENSE)，项目有权授权的译文采用 [CC BY-NC-SA 4.0](../LICENSE-TRANSLATIONS.txt)。完整许可见 [NOTICE](../NOTICE.md)。
