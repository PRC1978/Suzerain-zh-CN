# Suzerain 简体中文补丁

目前发布的是《中立视角》R4 文本预览，适用于 **Windows Steam 4.0.0（Build 27088448）**。

这版收录了《中立视角》从序章到后续分支的对白和选项，也补了日志、百科、人物档案、报告和节目决策。实机走过一条序章路线，进到了试播。后面的分支还在抽查，地图和部分界面也还有英文。

[下载 R4 源码](https://github.com/PRC1978/Suzerain-zh-CN-Completion/releases/tag/v4.0.0-r4) · [构建说明](docs/V4_PREVIEW.md)

## 怎么装

从发布页下载 **Source code (zip)**，解压后按构建说明，用自己的 Steam 游戏文件生成补丁。构建完成后先退出游戏，再双击输出目录里的 `install.bat`。要恢复原版就运行 `restore.bat`。

Steam 更新了游戏，或者想查有没有新汉化，可以先运行 `check-update.bat`。它会显示本地游戏版本，发现同版本有新版汉化时会给出发布页链接。

如果你玩的还是 **3.1.0 Build 175**，请用 [原项目的 3.1.0 安装说明](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion#安装与还原)。

## 来源和致谢

这是从 UCAS-ZTC 的汉化补全项目分出来的 4.0 适配。沿用了上游的资源处理工具、文件校验和备份做法，以及玩家已经熟悉的一些人名、地名和界面译法。 [原仓库](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion)

旧基础汉化由 **虾饺面z** 制作，**SweeneyJun** 整理了 Steam 稳定版镜像。这次把旧汉化用作术语和漏译对照。 [汉化原帖](https://tieba.baidu.com/p/10208533522) · [稳定版镜像](https://github.com/SweeneyJun/Suzerain-CN-Stable-SteamWin)

游戏是 **Torpor Games** 的作品。这个仓库提供自己构建补丁所需的代码和译文。代码采用 MIT，项目译文采用 CC BY-NC-SA 4.0。 [许可范围](NOTICE.md)
