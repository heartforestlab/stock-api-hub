"""快速开始示例：统一门面自动降级。

直接运行：python examples/quickstart.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stockapi import StockAPI

api = StockAPI()

# 1. 实时快照（自动按 东财→腾讯→新浪→网易 降级）
q = api.quote("600519")
print(f"{q.name}({q.symbol}) 现价={q.price} 涨跌幅={q.pct_chg}% 来源={q.provider}")

# 2. 日线 K 线（统一为 Bar 对象，volume=股, amount=元）
bars = api.kline("600519", limit=60)
print(f"获取 {len(bars)} 根日线，最新: {bars[-1].as_dict()}")

# 3. 转为字典便于存库/转 DataFrame
print(q.as_dict())
