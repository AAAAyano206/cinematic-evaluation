# 胎面与翻滚复核

在本仓根目录运行以下命令，使用仓库相邻的[实验档案](https://github.com/AAAAyano206/epic-scene-replication/tree/main/research/2026-12-29-tire)。

```sh
p=../epic-scene-replication/research/2026-12-29-tire
python3 tools/tread/guard.py "$p"
python3 tools/tread/continuity.py "$p/six/motion.npz"
python3 tools/tread/verify-media.py "$p/six" "$p/convergence"
```

逐帧几何检查用主仓 code/export.py 导出世界坐标胎面，再交给 clearance.py。依赖 Python 3.11+、NumPy、ffprobe 和 ffmpeg。盲评结论需独立审查后录入。1 mm 和角度差阈值是本轮分析阈值，未经真车验证。不得据此直接放行。
