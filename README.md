# 视频连续性审查

从已解码的图像定位需要审片的帧。支持检查屏幕运动方向、主体是否接近画面边缘、意外切镜、单帧闪变、近静止段和配对候选最早出现的像素差异。输出以零起算的帧号定位证据。

## 安装与用法

需要 Python 3.11 或更新版本、OpenCV 和 NumPy。运行环境中的 OpenCV 需要能解码输入视频。依赖安装后可断网使用。

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest -v

python3 continuity.py temporal clip.mp4 --cut 25 --cut 38
python3 continuity.py motion clip.mp4 first-labels.png last-labels.png
python3 continuity.py pair baseline.mp4 candidate.mp4 --max-frames 96
```

`temporal` 在 192×108 亮度图上标记超过阈值的帧间变化。帧号是新帧的编号，`--cut` 可重复填写剪辑表中的预定切口。闪变候选必须在单帧内出现并消退，近静止段按闭区间报告。阈值随片源亮度、运动和压缩变化，需要结合原速及逐帧画面判读。

`motion` 的两张 PNG 都须与视频原尺寸一致。像素值 0 表示背景，非零灰度值代表待跟踪的同一实例。双向稀疏 Lucas–Kanade 光流检查逐帧特征支持与往返一致性，输出向左、向右、横向位移过小或无法判断。边缘风险来自可靠跟踪位置和端点框大小的近似估计，适合定位构图复查范围。屏幕运动包含摄影机运动，不能直接解释为车辆朝向、驾驶侧或世界轨迹。遮挡、出画、低纹理、急变姿态和新增重复实例仍需逐段目视判断。

`pair` 比较同一帧号的颜色像素差。输入需有同样的时间基准、尺寸与裁切。默认要求帧数相同，可以显式限定首 N 帧并指定上下对称裁行。两条素材的编码、颜色变换或重裁切都可能改变最早差异帧。像素差超阈值只触发审片，无法判定物理原因。

## 现有视频实测

这些记录由工具解码主仓已公开的原创预演与实验视频后生成。表中帧号从零开始，媒体通过主仓回链查阅。

| 对照 | 重新测得的结果 | 证据 |
| --- | --- | --- |
| 三车预演与同端点 H3 生成，均为 144 帧 | 每条 432/432 个实例帧满足跟踪条件。三个编号的净屏幕横向移动为左、右、右。两条都没有按当前端点框估计触发边缘风险。 | [预演](data/curve-high-3.json) · [生成](data/curve-h3-3.json) |
| 港区单镜与多镜剪辑，各 144 帧 | 单镜没有超过 32 的切镜候选。多镜在 F25、F38、F52、F76、F104、F124 命中，均在预定切口内。 | [单镜](data/harbor-direct.json) · [剪辑](data/harbor-edit.json) |
| G53 第四代同种子 9653172 | 公开无声原始视频中央裁行、取前 96 帧，首个解码像素差在 F25。另用两条 96 帧审片转码做同一比较，首差提前到 F15。 | [原始流](data/g53-pair.json) · [审片转码](data/g53-pair-review.json) |

三车实验的通用检测器在原预演上的匹配曾低到 5 车 41/720、20 车 170/2,880。端点光流可改善已有特征的追踪覆盖，仍缺独立实例身份检测。G53 的审片也未能用形态变化确认车顶局部响应。这些负例决定了输出以候选帧为主。 [三车实测与失败检测](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-14-curve-scale) · [港区原速素材与切镜报告](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-14-harbor-motion) · [G53 原片与视觉审查](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-24-g53)

项目内的双向跟踪和切镜统计提炼自 [曲道光流](https://github.com/AAAAyano206/epic-scene-replication/tree/main/skills/curve-previs) 和 [港区切镜统计](https://github.com/AAAAyano206/epic-scene-replication/tree/main/skills/harbor-city)。配对差异沿用 [G53 解码诊断](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-24-g53/tools)。此仓加入边缘、闪变和近静止段候选，并用可控内存帧验证反例。

## 复查归档影片

随仓 **7 项离线测试**可直接运行。若已有含媒体的主仓本地副本，可在此仓根目录跑 **6 项真实视频对照**。需要主仓对应的 Git LFS 媒体实体，核对通过的记录同时绑定视频及掩码文件散列。已在 OpenCV 5.1.0 和 NumPy 2.5.5 复核。

```sh
python3 verify_media.py ../epic-scene-replication
```

边缘、闪变和近静止段目前有可控反例，真实长片的误报率、手持镜头和跨模板适用性待验证。下一轮宜用有标注的实拍切口、遮挡和出画样本测误报与漏检，再冻结各片源的阈值。

[P2.5 · 车身部件时序检验](p2-5/)
