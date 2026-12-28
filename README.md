# 多视角重建中，拿掉一张参考图会怎样

[主项目 · 第 09 项独立机位诊断](https://github.com/AAAAyano206/epic-scene-replication/blob/main/docs/research-repositories.md) · [原始实验、图像与逐像素复核](https://github.com/AAAAyano206/epic-scene-replication/tree/d1b8acbb572086c7b82623e07c766238a632c4bc/research/2026-12-26-prism78)

在两条街上，每次删除一个视角的颜色监督，重新拟合同一组三维高斯点。**12 次试验的目标角误差全部增加**，另一侧车身最严重。下图依次为原三维合成、六角监督、只用另五个角度监督。数据来自主仓 R90，街道源自 [Málaga Urban Dataset](https://w3.ual.es/~jlblanco/datasets/malaga-urban-dataset/) Extract 04，Blanco-Claraco、Moreno-Dueñas、González-Jiménez，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，已合成车辆并裁切。

![三个相机的对照](examples/side.png)

|街段|六角监督|目标角留出|退化角度|
|---|---:|---:|---:|
|弯街|5.819|24.039|6/6|
|直街|4.573|19.43|6/6|

RGB 平均绝对误差以 255 为尺度，比较不透明度大于 0.84 的车体和已对齐的生成参考。两街各自拟合，每个参与角更新 60 次。生成参考共用六格构图，几何也已知，因此这是同角颜色依赖检验。无法据此推断真实材质或完全未见机位的误差。

## 本地复核

Python 3.10 以上，无额外依赖。在仓库根目录运行以下命令。

```bash
python3 audit.py examples/r90.json
python3 -m unittest -v
```

程序从逐角记录重算均值，检查训练索引、抽样日志、更新量、退出状态和扩框外变化声明。原报告路径指向历史实验工作目录。若需从 PNG 重新核算背景，请运行主仓的 check-omit.py。这里不能验证日志以外未披露的训练输入。

对新实验可用 `isolation(targets, sources)` 核对五个环节。传入同一采集命名空间下的相机编号。未报告的环节标为 unknown，确实不用任何相机的环节才传空列表。标定来源和原照的预处理仍需额外审查。

## 研究记录

首轮保留了 R90 的负结果和模拟泄漏、背景串改及缺角的回归测试。后续追踪从原始多视角观测重建的严格留出，单独报告可见面积，防止只输出容易的区域。
