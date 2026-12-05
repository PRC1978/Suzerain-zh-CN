# Suzerain 4.0 简体中文补丁

R5 适用于 Windows Steam 4.0.0，Build ID **27088448**，游戏内显示 Build 215。

## 安装与还原

1. 如果安装过旧版汉化，先用对应的安装器还原游戏文件。
2. 退出游戏，用 Git 获取 R5 源码。

   ```powershell
   git clone --branch v4.0.0-r5 --depth 1 https://github.com/PRC1978/Suzerain-zh-CN-Completion.git Suzerain-R5
   ```

3. 打开 `Suzerain-R5`，双击 `安装汉化.bat`。需要 Python 3.10 或更新版本。安装器会从本机 Steam 原版文件生成补丁，校验成功后备份并安装。

输出目录 `out\Suzerain_CN_4.0.0_R5` 内的 `check-update.bat` 可查看本地文件状态和同版游戏的 GitHub 更新。发现新版时会显示链接。运行 `restore.bat` 可以恢复原版，请保留游戏目录里的 `_patch_backup`。

R5 包含《中立视角》对白与资料校订、收藏和设置等界面补译，以及少量索德兰和里齐亚文本。地图贴图尚未纳入。旧《里齐亚》存档不在适配范围内。

## 手动构建

```powershell
python -m pip install UnityPy==1.25.4 pefile==2024.8.26
python build_v4_preview.py --game 'D:\SteamLibrary\steamapps\common\Suzerain' --out 'out\Suzerain_CN_4.0.0_R5'
```

需要指定路径时可运行 `install.bat -GameRoot 'D:\SteamLibrary\steamapps\common\Suzerain'`。加 `-Offline` 可跳过在线检查。

## 作者与来源

- 游戏原作和世界设定由 **Torpor Games** 创作。
- 上游由 **UCAS-ZTC 与 Suzerain zh-CN Completion 贡献者**维护。这次沿用了上游资源处理工具、校验和备份做法及部分人名、地名与界面术语。 [上游原仓库](https://github.com/UCAS-ZTC/Suzerain-zh-CN-Completion)
- 基础汉化作者为百度贴吧用户 **虾饺面z**，**SweeneyJun** 维护 GitHub 稳定版镜像。旧汉化和贴吧 260708f1（3.1.0 V175）地图选装包用于术语与漏译对照。 [汉化原帖](https://tieba.baidu.com/p/10208533522) · [稳定版镜像](https://github.com/SweeneyJun/Suzerain-CN-Stable-SteamWin)

工具代码采用 [MIT](../LICENSE)，项目有权授权的译文采用 [CC BY-NC-SA 4.0](../LICENSE-TRANSLATIONS.txt)。完整许可见 [NOTICE](../NOTICE.md)。
