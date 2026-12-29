# 两车翻滚否决与几何复核

在本仓执行 `python3 tools/suspension/gate.py ../epic-scene-replication/research/2026-12-29-suspension`。核对频率变化、三档全子步承力、转向、无墩反例及穿入，缺少证据时不放行。`audit.py` 读同目录任一求解组的 motion.npz 计算两个未变形包围盒组的有符号间距。直接以未变形外廓做初碰检查会计入真实可压缩空间，属于保守拒绝。三维代理与二维投影并列留存。仅主仓配对脚本负责真实影片盲审归档。
