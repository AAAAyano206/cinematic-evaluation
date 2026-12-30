# 同四秒短墩可见性 · Near 与 Hazard

**Hazard 适合作短墩显著性的单变量对照。** 黄黑色块让入画端面、遮挡前的短墩轮廓和从车后重新露出的同一物体更好辨认。它沿用 Near 的机位和轨迹。首载窗 **P182** 两版都还有相当一段墩体露在车头旁，但到 **P185**，强色差只覆盖画内投影的 **20.8%**。第二轮墩载荷峰值 **P196** 仅余 **1.6%**。黄黑条能帮助追踪短墩，两个载荷窗都不足以连续辨认轮胎的实际支点。 [Near 原速](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/near/normal.mp4) · [Hazard 原速](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/hazard/normal.mp4)

## 对齐与测量

- 两个本地原速文件均从零开始，**1536×864、120 fps、480 帧、4.000 秒**。下文 P 为零基物理帧，`P/120` 为画面时间，力学载荷在随后半开窗累计。两份渲染记录的相机和轨迹摘要相同，`surface.npy` 也逐字节相同。共同轨迹命中本地 `nearestsoft1/motion.npz`，轮墩正载为 **[P182,P191)** 和 **[P195,P199)**，峰值在 P196。Hazard 的脚本只替换短墩顶点颜色，沿墩长和高度排黄黑带。 [Near 收据](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/near/render.json) · [Hazard 收据](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/hazard/render.json) · [共用轨迹](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/solver/nearestsoft1/motion.npz) · [配色改动](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/hazard.py#L5)
- 两个 MP4 按原尺寸逐帧解码，用归档主机位投影短墩的 8 个渲染角点，把凸包裁到画内。画内凸包面积记作 `A`。`N` 为凸包中同刻两片的 RGB 最大通道绝对差达到 **40/255** 的像素数。`N/A` 用作色块可读范围的近似。降低到 25 或提高到 70，收缩、近全遮挡、重新露出的时段相同。凸包没有扣除车身遮挡，边缘还受透明度和压缩影响，因此这个比例只用于定位遮挡和复核帧，不能当作精确实体可见面积。 [短墩角点](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-refit/shot/code/stage.py#L86) · [机位投影](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/code/camera.py#L10) · [归档机位路径](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/inputs/camera.npz)

## 逐帧所见

编码前渲染帧摘要有 **76/480** 帧不同，正好是 **P169–244（1.408–2.033 秒，含首末）**。色块从画面右边进入，在同一连续镜头从画面左边退出。解码后在凸包内，除了 P199 的强色差为零，P169–244 均测到强色差像素。P198–204 大多仅有极小残片，须用画面区分编码残差与能辨认的墩体。

| 物理帧 | 色差面积 `N/A` | Near、Hazard 的可见范围和遮挡 |
| --- | ---: | --- |
| P169、P177、P180 | **622/622、17,772/17,772、17,261/17,268** | P169 两版只有右缘裁进一角，Hazard 明显是黄色尖角。到 P177，灰白墩和黄黑墩均可见为完整的独立短墩，顶面与端部可分。P180 近车已逼近，仍有完整可读轮廓。 |
| P181、P182、P184、P185 | **95.7%、83.7%、39.9%、20.8%** | P181 起近车车头和前轮一侧逐步挡住近车侧的墩体。P182 能看清外露条带和前轮相邻，不能沿胎缘一直看进受挡处。P184 主要剩车头外的一段，P185 黄黑版仅存外露小段，灰白版同处更容易和路面高光混在一起。 |
| P186–197 | **1.5%–8.7%**。P189 **941/15,644**，P196 **242/14,984** | 车身与轮组遮住大部分短墩。P187–194 的亮斑主要是左右位置随摄影连续迁移的车底残片。P196 靠后轮下方只见小块黄带，Near 同处仅有弱灰边。两版均看不清短墩端面到承力点的连续轮廓。 |
| P198–204 | **0–0.6%**，每帧至多 **81 px**，P199 **0 px** | 短墩近全遮挡。P198–203 凸包内没有满足黄色门槛的强差像素。P204 只见车尾下缘极小边角。 |
| P205、P210、P215、P219–230 | **4.3%、44.1%、82.2%、约 100%** | 短墩向画面左侧从抬起的车尾下重新露出。P205 黄黑小块先恢复可辨，P210 可认出独立墩身的一段，P219 起顶面和端部再次完整可读，Near 也能重新看清灰白几何。 |
| P231–244、P245 | P244 **386/387**，P245 **画内投影为零** | 末段面积缩小主要因出框。P244 只剩画面左缘窄条，P245 两版均已出框。 |

黄色门槛用于复核 P198–204。在上述强色差像素内要求 Hazard 的 `R>90`、`G>65`、`R−B>65`。帧号可在两个原速文件逐帧追读。若使用每五帧取一帧的 24 fps 引导，**F036＝P180** 仍能看清完整墩体，接下来的 **F037＝P185** 已只剩约五分之一；第二次载荷附近的 **F039＝P195** 剩 **2.6%**。 [Near 原速](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/near/normal.mp4) · [Hazard 原速](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-contact/hazard/normal.mp4) · [五取一规则](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-29-coupled/code/guide.sh#L3)

**对照价值。** 这组可区分看不清是因为短墩与路面对比弱，还是因为车身挡住墩体。前者在 P169–185 及 P205 后有可复核的改善，后者在 P186–204 仍主导，尤其覆盖 P195–198 的第二次载荷。它不能单独证明主镜读清绊轮受力，也不能证明配色会传递到后续成像。本轮只复核指定的两条本地物理渲染和对应数据，无新渲染、无新审片。跨模板待验证。 [四秒物理对照口径](https://github.com/AAAAyano206/epic-scene-replication/blob/main/research/2026-12-30-retake/physics.md)
