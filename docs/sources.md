# 源码与数据来源

沿用原仓逐帧亮度差思路，改用独立 FFmpeg 灰度解码，并新增几何、时间及姿态对照。

- [video-continuity-audit 的 audit_temporal](https://github.com/AAAAyano206/video-continuity-audit/blob/a3d89c9d22d3c8c137c5f85a21415f0fdf19ed9b/continuity.py)

CPU 样例只使用项目生成的合成场景。Python、FFmpeg 和模型权重沿用各自的分发条款。
