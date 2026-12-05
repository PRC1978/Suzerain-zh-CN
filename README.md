# Suzerain 简体中文补丁

汉化补丁 **0.5.0** 适用于 **Windows Steam 4.0.0（Build 27088448）**。

这版修正了《中立视角》的对白错位、报道漏句和部分用词，也补上若干游戏界面和确认框的中文。索德兰和《里齐亚》包含本轮核实的补译条目。旧《里齐亚》存档不在适配范围内。

[0.5.0 发布说明](https://github.com/PRC1978/Suzerain-zh-CN/releases/tag/v0.5.0)

汉化在这里免费提供。项目译文按 CC BY-NC-SA 4.0 授权。

## 怎么装

先退出游戏，再取得 [0.5.0 仓库源码](docs/V4_PREVIEW.md#安装与还原)，双击 **安装汉化.bat**。程序会找到 Steam 游戏目录，从本机原版文件生成补丁，备份后安装。需要 Python 3.10 或更新版本。首次运行会在仓库目录里准备所需依赖。

装过预览版或其他汉化的话，先用原安装器还原，再运行这一版。

仓库里有脚本、译文和说明。补丁在本机 `out` 目录生成，里面有恢复原版用的 `restore.bat`。 [安装细节](docs/V4_PREVIEW.md)

Steam 更新了游戏，或者想查有没有新汉化，可以先运行 `check-update.bat`。它会显示本地游戏版本，发现同版本有新版汉化时会给出发布页链接。

如果你玩的还是 **3.1.0 Build 175**，请用 [原项目的 3.1.0 安装说明](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion#安装与还原)。

## 来源和致谢

这是从 UCAS-ZTC 的汉化补全项目分出来的 4.0 适配。沿用了上游的资源处理工具、文件校验和备份做法，以及玩家已经熟悉的一些人名、地名和界面译法。 [原仓库](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion)

旧基础汉化由 **虾饺面z** 制作，**SweeneyJun** 整理了 Steam 稳定版镜像。这次把旧汉化用作术语和漏译对照。 [汉化原帖](https://tieba.baidu.com/p/10208533522) · [稳定版镜像](https://github.com/SweeneyJun/Suzerain-CN-Stable-SteamWin)

游戏是 **Torpor Games** 的作品。这个仓库提供自己构建补丁所需的代码和译文。代码采用 MIT，项目译文采用 CC BY-NC-SA 4.0。 [许可范围](NOTICE.md)
