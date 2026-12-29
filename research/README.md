# 日线观察快照

此目录是 StockCompass 的离线研究模块。它只处理调用者提供的单标的日线与交易日历，不注册路由、定时任务或交易入口。依赖 Python 3.12 标准库。输出用于解释自选标的变化，不构造信号、仓位或综合评分。

## 调用方式

```python
from datetime import datetime
from research.factor_evidence import snapshot

def close_record(code, day, exchange_sessions, rows, batch, observed):
    return snapshot(
        code, day, exchange_sessions, rows, source=batch,
        cutoff=datetime.fromisoformat(observed),
    )
```

- 输入证券代码为六位字符串。交易日和日期用 YYYY-MM-DD。调用方提供严格升序、去重的交易所交易日历，每只证券传入按日期筛好的小窗口，避免逐只重扫全市场。
- 传入只属于一个行情版本的不复权日线。每行含 code、day、open、high、low、close、vol、change。成交量单位保持一致，change 是涨跌额，非涨跌幅。source 填入来源及批次标识。
- 当时可见模式需要带时区的 cutoff，且每行需要可信的 available_at，即该版本进入系统并可用于计算的时间。晚到、未知或早于收盘的时间都会阻止计算。调用方必须按版本保留原始输入，本函数不能识别以旧时间戳覆盖历史行情的情况。
- 无 cutoff 时一律标为 reconstructed，限历史解释。结果的 day 是窗口末日。若要检验突破前结构，传入突破前一个交易日，不能把突破当日数据混入窗口。
- 窗口需连续21个交易日。四项均输出原始比值，区间和平均振幅展示时乘100。成交量比的分母不含当日。收敛比的分母为最早15日振幅均值。具体公式见 DEFINITIONS，公式、口径或质量规则改变须升级 VERSION。
- 同一时点的版本、来源、窗口输入、公式与结果生成确定性摘要，顺序无关。发布方应另存快照及输入版本，禁止原地覆盖。当前库不负责持久化。
- reason 为空代表就绪。flat_baseline 仅收敛比为空。其他失败状态无可用值。未开市、历史不足、缺失、重复、断价与无效数据均不隐式补零。前端需显示状态，不能将空值解释为风险降低。
- 单测执行 `python -m pytest tests/d8q/test_factor_evidence.py -q`。全量门禁执行 `python -m pytest tests/d8q/ -q` 和 `ruff check .`。

## 收盘批次比较接口

`research.factor_report.report(codes, as_of, root, read_bars)` 使用沪深300已发布批次中的日期序列作为交易日参照。优先读取同日文件，其次使用最新文件中覆盖的日期。未指定日期时返回最近已发布日，指定日期无法覆盖时抛出 NoSession，不替换为临近日。该日期依据为市场基准记录，不是单独维护的交易所日历。

- codes 为 1 至 20 个不重复的六位代码。read_bars 接收代码列表、起日和止日，负责单次只读查询。取22个交易日以覆盖相邻两日的21日窗口。
- current、previous 提供原四项及单日、近5日、此前15日平均振幅。state 比较当期与历史基准，delta 为各值相对上一交易日的算术差。缺失值和分母为零的项目不生成变化量。
- 当前行情表缺少每条日线的可用时间，接口只允许 reconstructed。base_snapshot_id 标识底层四项快照，comparison_id 覆盖完整计算和公式。输入修订会改变编号。本模块不落库。
- 对外适配由 d8q-analysis-mcp 的 factor_api.py 提供。线上仅分发本目录三个 Python 文件到分析服务的独立发布目录，不依赖 Compass 的 Web 或交易调度进程。
