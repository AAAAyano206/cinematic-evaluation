# 成片车身与轮面测量

**四条 P3 旧片都能从像素测出相对路面的车身位移。** R14 press6 与同机位 R13 post6 的投影前向运动均在约 1.83 秒出现低谷，片尾恢复到相近水平。轮面正对程度随时间变化，单靠这些画面拟合仍不能确认三维打轮方向。P3 未放行，跨模板待验证。

## 运行

依赖 Python 3.11+、OpenCV 与 NumPy。本机实跑为 Python 3.15.2、OpenCV 5.1.0。脚本只读视频，结果为标准输出上的单个 JSON。四个旧片自带搜索窗，视频改名后可指定 `--profile`。

```sh
python3 -B research/2026-12-28-parallax/motion/audit.py /path/to/press6.mp4
python3 -B research/2026-12-28-parallax/motion/audit.py /path/to/candidate.mp4 --profile press6
python3 -B research/2026-12-28-parallax/motion/audit.py /path/to/candidate.mp4 --seeds /path/to/wheels.json
```

同构图候选可复用旧片搜索窗。换机位时提供一条或多条搜索窗关键帧。每行九列依次为归一化时间、前轮圆心 x/y 和半径 rx/ry、同侧后轮圆心 x/y 和半径 rx/ry。x、rx 除以原画宽，y、ry 除以原画高，时间以首帧为 0、末帧为 1。先后顺序由前后轮标签决定。新机位若缺少搜索窗，返回 `needs_wheel_seeds`。默认以每秒最多 60 个样点分析，`--road-top` 用于把路面候选区域的上缘下移。抽样时钟使用视频名义帧率。

## 测的是哪些画面线索

- 搜索窗只限定搜索区域。脚本用像素中轮辋与轮胎边缘的亮度差拟合椭圆。两轮中心的中点提供 `body_midpoint_px`，后轮中心到前轮中心给出 `nose_image_deg`。图像 x 向右、y 向下，0° 向右。失败样点省略相应值。
- `front_rim_minor_major` 和 `rear_rim_minor_major` 是投影轮面短轴与长轴的比值。`front_minus_rear_rim_ratio` 对照同一帧两轮。椭圆清楚拉长时还输出主轴的图像角，模 180°，搜索窗的倾角候选为 −12°、0° 和 12°。轴比和倾角会受机位、光照、轮辋遮挡与轮胎外缘干扰。椭圆轮廓自身无法给出真实左打或右打，也不能测轮辐滚转相位。
- 在车下方追踪沥青、道路标记和裂纹，用 Lucas–Kanade 光流做正反向一致性检查，再用随机抽样一致性（Random Sample Consensus，RANSAC）拟合路面单应性。用单应性预测前一样点的轮下近似接地点在当前画面中的位置。在当前样点实测位置中减去该路面预测位置，得到 `road_relative_step_px`。位移沿车头投影方向分解为前向和横向。前向为正表示向车头方向前进。
- 速度单位为每秒经过多少个**画面中的轴距**。原始样点含每步位移、光流内点数及中位重投影误差。排序用 `summary.road_forward_axles_s`，以约 0.2 秒的局部均值减轻逐帧轮心抖动。首尾各取 0.5 秒，片中最低值是有效 0.5 秒窗口的最小中位数。有效样点不足半窗即省略该时段。
- 同机位、同尺度候选可比较速度低谷、回升与两轮轴比差。跨机位的轴距缩短、透视变化或相机转动会改变指标。相机误配、路面特征稀少、轮下点过度外推以及镜头切换均会降低可信度。轮辋搜索窗限单车连续镜头，结果没有米制速度或世界坐标标定。

## 旧片复测

旧片皆为项目原创，1280×720、120 fps、4 秒。每片取 240 个样点，最多 239 个相邻步。表中前向数字单位为投影轴距／秒。四次本地运行每条约 4.8–4.9 秒。散列、配置、分位数、30 Hz 缺测对照和合成位移对照见 [verification.json](verification.json)。

| 原速成片 | 有效路面步数 | 开头 0.5 秒 | 中间低谷（中心时刻） | 结尾 0.5 秒 |
| --- | ---: | ---: | ---: | ---: |
| [R14 press6](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-recheck/recovery/take-14/press6.mp4) | 239/239 | 9.31 | 5.82（1.83 秒） | 9.65 |
| [R14 scrub3](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-recheck/recovery/take-14/scrub3.mp4) | 234/239 | 7.85 | 5.98（1.28 秒） | 8.66 |
| [R14 sweep2](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-recheck/recovery/take-14/sweep2.mp4) | 233/239 | 3.40 | 3.14（0.93 秒） | 4.06 |
| [R13 post6](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-28-recheck/recovery/take-13/post6.mp4) | 239/239 | 9.31 | 5.91（1.83 秒） | 9.72 |

将采样降到 30 Hz 后，press6 和 post6 的有效原始路面步分别减为 103/119 和 99/119，首段均缺测。60 Hz 复测补齐首尾段。另用 30 帧、30 fps 的合成对照把背景和车一起平移每帧 1 px，测得前向中位数 0.00009。只给车叠加向前每帧 2 px，投影轴距为 180 px，测得 0.33178，理论为 0.33333。

旧片搜索窗由代理查看抽帧后标注，脚本机械拟合和计算，用户额外参与为零。筛选到有价值的新候选后，原速复看动作是否容易读出，尤其是反打、车身侧滑和恢复时机。
