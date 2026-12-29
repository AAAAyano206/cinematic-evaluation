# 双车四秒独立否决

把 [主仓](https://github.com/AAAAyano206/epic-scene-replication) 放在同级。运行以下命令，第一项预期退出 1，表示实测否决。第二项只测刚性圆柱的径向余量，外部车壳是代理面。

```sh
p=../epic-scene-replication/research/2026-12-29-register
s=../epic-scene-replication/research/2026-12-29-suspension
python3 tools/register/check.py "$p/trapped" "$p/secondx2" "$p/secondx4" --spring "$s/spring" --spring-replay "$s/replay.json"
python3 tools/register/rim.py "$p/trapped/motion.npz" --wheels all
```

频率、旧伤、末段姿态和每子步顶载同时检查。物理数值通过也仍需独立审片。
