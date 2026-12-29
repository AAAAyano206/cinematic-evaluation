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

## R91 · 从采集源重建

[主仓方法和逐角报告](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-fusion91/audit) · [预测深度图](examples/r91.png)

用 [3DRealCar](https://github.com/xiaobiaodu/3DRealCar_Toolkit) 同一采集的 122 个训练源。排除旧开发集和六个新目标，目标相机参数用于确定视线，目标照片和深度留给评分。运行 `python3 sealed.py` 复核训练来源、四种文件散列、预测图散列和共同像素误差。相同内容更换编号、邻源越界均有回归测试。散列只能发现完全相同的文件。共享上游相机标定、相邻机位相关性和首次评分后的返工影响仍然存在。

|邻源数量|实测支持区覆盖|深度一致|共同像素颜色误差|
|---|---:|---:|---:|
|1|67.44%|23.63%|31.49|
|5|97.49%|66.86%|21.75|
|15|99.26%|65.59%|21.56|

表格从归档逐行值重算再取整，与先合并原始浮点再取整可能相差 0.01 个百分点。新增来源也能新增遮挡错误。00686 的实测深度范围只有 4,780 像素。这个范围内覆盖达到 100% 时，整辆车仍有重要缺口。第二次观察使用相同目标，属于开发复验。

## R95 · 同种子跨节点与画面漂移

[主仓输入和核验](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-relight95/audit) · [跨节点结果](examples/r95-host.json)

安装 NumPy、Pillow 和 opencv-python-headless，执行 `python -m unittest test_plate_guard`。五项合成测试涵盖一致图像、只改车框、三像素整体平移、无纹理和非法尺寸。接口 `plate_guard.evaluate(a,b,box,rings)` 输入两张 BGR 图、含端点的车框和可选的轮圈椭圆列表，每个椭圆依次填中心横纵坐标和两个半轴。所有坐标都在基准图上。只做同宽高比采样，不先配准。审计车框外加 32 像素以外的背景、双向光流和轮辐角向波形。无纹理记为空值。位置偏差和照明都影响相关性，相关性无法单独确认车辆身份。

跨节点验证可用 `python check-host.py BASE REPEAT`，BASE 下有 final.json 和 final/{arc,lane}，REPEAT 下有 report.json 和同结构的 final。两节点种子 91741 的 12 张 800×600 输出逐像素相同。只验证一套输入与实现，未验证泛化或实拍感。

## R98 · 同车跨角度审计

[六角投影对照与复算](gap98/README.md)。固定外壳后，着色源最小间隔从 0° 增至 25°，误差由 31.94 升至 38.48。局部平面和宽角融合将其降到 36.83，仍有可辨认的结构错误。

[P1 R100 · 固定背景与轮面返工审计](photo100/README.md)

[R106 · 暗街摄影与轮面共享的三种子对照](lane106/README.md)

## R111 · 部件互斥与匿名复核

[二乘二对照与合成测试](r111/README.md)。两分支改动交集为零，轮面修订仍未超过 R106f 的身份基准。

## R112 · 机坪固定相机车身点位

[三次留角复算](r112/README.md)。从 02、04 推算 03 时，左前轮心偏 38.9 原图像素，左前门把手偏 29.6 像素，误差延伸到前门和 B 柱。

[P3.5 · 三机同步](p3-5/)

[P4.3 · 先超后并线](p4-3/)

[P5.6 第一轮同轨迹盲审](p5-6a/)

[P5.6 复验与多机位](p5-6/)

[P6.6 双车运动与损伤视觉复验](p6-6/)

[P7 · 分离轴审计与逐帧复核](p7-inversion/)
