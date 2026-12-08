import os
import sys

curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
path = os.path.split(rootPath)[0]
print(curPath,rootPath,path)

sys.path.append(path) # 这句是为了导入_config
sys.path.append(rootPath)

import logging

from stockfetch.db_kdj import *
from stockfetch.db_asi import *
from stockfetch.db_bias import *
from stockfetch.db_boll import *
from stockfetch.db_macd import *
from stockfetch.db_rsi import *
from stockfetch.db_vr import *
from stockfetch.db_wr import *
from stockfetch.db_ma import *
from calc_indicator import *

from src.analysis import *
import json

import pymysql
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from compass.data.database import Database
from buy.Config import taskConfig as config

def test_000001():
    #TODO 遍历所有大盘股票，每天把所有的指标都再计算一次
    calcIndicatorAndSaveToDB("601168","20241216")


# test_000001()

def testAnalysis():
    analysis = ASIAnalysis("600036")
    analysis.action()
    # analysis.executeStrategy()

    analysis = BOLLAnalysis("600036")
    analysis.action()

    analysis = BIASAnalysis("600036")
    analysis.action()
    analysis = RSIAnalysis("600036")
    analysis.action()

    analysis = KDJAnalysis("600036")
    analysis.action()
    
    #统计上述所有策略执行成功的次数
    analysis = StrategyAggregation("600036")
    analysis.action()
    
    pass

# testAnalysis()




def testWin(code,endDate):
    
    #设置数据来源
    set_data_backend(DBDataBackend())

    #获取数据
    T(endDate)#日期必须是开盘日（有数据的那一天）
    S(code)

    print("=======================================")
    print("CLOSE",CLOSE,C[len(CLOSE)-1],len(C))
    print("DATETIME",DATETIME)

    win = 0
    win_pct = 0
    lose = 0
    lose_pct=0
    balance = 0

    for i in range(len(CLOSE)):
        v = CLOSE[i] - OPEN[i]
        v = v/OPEN[i]
        if CLOSE[i] > OPEN[i]:
            win += 1
            win_pct += v
        elif CLOSE[i] < OPEN[i]:
            lose += 1
            lose_pct += v
        else:
            balance += 1

    print(f"当日情况 Win: {win},{win_pct}%, Lose: {lose},{lose_pct}%, Balance: {balance}")

    win = 0
    lose = 0
    balance = 0

    prev_close = CLOSE[0] 
    for i in range(1, len(CLOSE)):
        if CLOSE[i] > prev_close:# 当前和前一天比较
            lose += 1
        elif CLOSE[i] < prev_close:
            win += 1
        else:
            balance += 1
        prev_close = CLOSE[i]

    print(f"与昨日收盘对比 Win: {win}, Lose: {lose}, Balance: {balance}")


# testWin('600036','20240130')


def rsi_trend(code,endDate):
    analysis = RSIAnalysis(code)
    result = analysis.predict_linear_trend(endDate)
    print(result)

def kdj_trend(code,endDate):
    analysis = KDJAnalysis(code)
    result = analysis.predict_linear_trend(endDate)
    print(result)

def ma_trend(code,endDate):
    analysis = MAAnalysis(code)
    result = analysis.predict_linear_trend(endDate)
    print(result)

def macd_trend(code,endDate):
    analysis = MACDAnalysis(code)
    result = analysis.predict_linear_trend(endDate)
    print(result)

def volume_trend(code,endDate):
    analysis = VOLUMEAnalysis(code)
    result = analysis.predict_linear_trend(endDate)
    print(result)

def rsi_determine_strength(code,endDate):
    analysis = RSIAnalysis(code)
    result = analysis.determine_strength(endDate)
    print(result)

def kdj_determine_strength(code,endDate):
    analysis = KDJAnalysis(code)
    result = analysis.determine_strength(endDate)
    print(result)

def macd_determine_strength(code,endDate):
    analysis = MACDAnalysis(code)
    result = analysis.determine_strength(endDate)
    print(result)

def rsi_check_cross(code,endDate):
    analysis = RSIAnalysis(code)
    result = analysis.check_cross(endDate)
    print(result)

def kdj_check_cross(code,endDate):
    analysis = KDJAnalysis(code)
    result = analysis.check_cross(endDate)
    print(result)

def kdj_head_bottom(code,endDate):
    analysis = KDJAnalysis(code)
    result = analysis.identify_head_and_bottom(endDate)
    print(result)

def predict_trade(code,endDate):
    analysis = TradeAnalysis(code)
    result = analysis.predict_trade(endDate)
    print(result)


def _load_combined_data(code):
    sql = (
        "SELECT a.stock_code, a.date, a.open, a.close, a.high, a.low, "
        "a.volume, a.turnover_rate, "
        "b.ma5, b.ma10, b.ma20, b.ma30, b.ma60, "
        "b.boll_up, b.boll_mid, b.boll_low, "
        "b.macd_macd, b.macd_dif, b.macd_dea, "
        "b.rsi_6, b.rsi_12, b.rsi_24, "
        "b.kdj_k, b.kdj_d, b.kdj_j "
        "FROM stock_data_daily a, indicators_daily b "
        "WHERE a.stock_code = %s AND a.stock_code = b.stock_code AND a.date = b.date "
        "ORDER BY a.date"
    )
    with Database() as db:
        count, rows = db.select_many(sql, (code,))
        cols = [t[0] for t in db._cursor.description]
    return pd.DataFrame(rows, columns=cols)


from compass.multistrategy.indicators import summarize, summarize_json

def summery_trade(code,endDate):
    return summarize(code,endDate,_load_combined_data(code))

def summery_trade_json(code,endDate):
    return summarize_json(code,endDate,_load_combined_data(code))

from stockdata.stock2_rules import buy_advice_v2





if __name__ == '__main__':
    endData = '20240915'
    # rsi_trend('600036',endData)
    # rsi_determine_strength('600036',endData)

    # kdj_trend('600036',endData)
    # kdj_determine_strength('600036',endData)

    # macd_trend('600036',endData)
    # macd_determine_strength('600036',endData)

    # ma_trend('600036',endData)
    
    # volume_trend('600036',endData)

    # rsi_check_cross('600036',endData)
    # kdj_check_cross('600036',endData)

    # #KDJ的头底判定
    # kdj_head_bottom('600036',endData)

    # #交易分析
    # predict_trade('600036',endData)

    # #综合分析
    print('综合分析')
    data = summery_trade_json('600036',endData)
    # print(data)
    result = buy_advice_v2(data)
    print(result)
    print('综合分析 end')


    pass


