"""Compute stock2 evidence from supplied daily bars and indicators."""
import json
from src.analysis import RSIAnalysis, KDJAnalysis, MACDAnalysis, MAAnalysis, VOLUMEAnalysis, TradeAnalysis

def _make_rsi_df(combined_df):
    df = combined_df[['stock_code', 'date', 'open', 'close', 'high', 'low', 'volume',
                      'ma5', 'ma10', 'ma20', 'ma30', 'ma60', 'rsi_6', 'rsi_12', 'rsi_24']].copy()
    df = df.rename(columns={'rsi_6': 'rsi_1', 'rsi_12': 'rsi_2', 'rsi_24': 'rsi_3'})
    return df


def _make_kdj_df(combined_df):
    df = combined_df[['stock_code', 'date', 'open', 'close', 'high', 'low', 'volume',
                      'kdj_k', 'kdj_d', 'kdj_j']].copy()
    df = df.rename(columns={'kdj_k': 'k', 'kdj_d': 'd', 'kdj_j': 'j'})
    return df


def _make_macd_df(combined_df):
    df = combined_df[['stock_code', 'date', 'open', 'close', 'high', 'low', 'volume',
                      'macd_macd', 'macd_dif', 'macd_dea', 'rsi_6', 'rsi_12', 'rsi_24']].copy()
    df = df.rename(columns={'macd_macd': 'macd', 'macd_dif': 'diff', 'macd_dea': 'dea',
                            'rsi_6': 'rsi_1', 'rsi_12': 'rsi_2', 'rsi_24': 'rsi_3'})
    return df


def _make_ma_df(combined_df):
    df = combined_df[['stock_code', 'date', 'open', 'close', 'high', 'low', 'volume',
                      'ma5', 'ma10', 'ma20', 'ma30', 'ma60',
                      'rsi_6', 'rsi_12', 'rsi_24']].copy()
    df = df.rename(columns={'rsi_6': 'rsi_1', 'rsi_12': 'rsi_2', 'rsi_24': 'rsi_3'})
    return df


def _make_volume_df(combined_df):
    df = combined_df[['stock_code', 'date', 'open', 'close', 'high', 'low', 'volume',
                      'macd_macd', 'macd_dif', 'macd_dea', 'rsi_6', 'rsi_12', 'rsi_24']].copy()
    df = df.rename(columns={'macd_macd': 'macd', 'macd_dif': 'diff', 'macd_dea': 'dea',
                            'rsi_6': 'rsi_1', 'rsi_12': 'rsi_2', 'rsi_24': 'rsi_3'})
    return df


def _make_trade_df(combined_df):
    df = combined_df[['stock_code', 'date', 'open', 'close', 'high', 'low', 'volume',
                      'turnover_rate', 'ma5', 'ma10', 'ma20', 'ma30', 'ma60',
                      'boll_up', 'boll_mid', 'boll_low',
                      'macd_macd', 'rsi_6', 'kdj_k']].copy()
    df = df.rename(columns={'boll_up': 'upper_v', 'boll_mid': 'mid_v', 'boll_low': 'lower_v',
                            'macd_macd': 'macd', 'rsi_6': 'rsi_1', 'kdj_k': 'k'})
    return df

def summarize(code,endDate,combined_df):
    data = {}

    # ONE query instead of 6


    # RSI
    analysis = RSIAnalysis(code)
    analysis.set_data(_make_rsi_df(combined_df))
    result = analysis.predict_linear_trend(endDate)
    data['rsi_trend'] = result
    result = analysis.determine_strength(endDate)
    data['rsi_strength'] = result
    result = analysis.check_cross(endDate)
    data['rsi_cross'] = result

    # KDJ
    analysis = KDJAnalysis(code)
    analysis.set_data(_make_kdj_df(combined_df))
    result = analysis.predict_linear_trend(endDate)
    data['kdj_trend'] = result
    result = analysis.determine_strength(endDate)
    data['kdj_strength'] = result
    result = analysis.check_cross(endDate)
    data['kdj_cross'] = result
    result = analysis.identify_head_and_bottom(endDate)
    data['kdj_head_bottom'] = result

    # MACD
    analysis = MACDAnalysis(code)
    analysis.set_data(_make_macd_df(combined_df))
    result = analysis.predict_linear_trend(endDate)
    data['macd_trend'] = result
    result = analysis.determine_strength(endDate)
    data['macd_strength'] = result

    # MA
    analysis = MAAnalysis(code)
    analysis.set_data(_make_ma_df(combined_df))
    result = analysis.predict_linear_trend(endDate)
    data['ma_trend'] = result

    # Volume
    analysis = VOLUMEAnalysis(code)
    analysis.set_data(_make_volume_df(combined_df))
    result = analysis.predict_linear_trend(endDate)
    data['volume_trend'] = result

    # Trade
    analysis = TradeAnalysis(code)
    analysis.set_data(_make_trade_df(combined_df))
    result = analysis.predict_trade(endDate)
    data['trade'] = result

    return data

def summarize_json(code,endDate,combined_df):
    # print('综合分析')
    data = summarize(code,endDate,combined_df)
    # print(data)
    # print('综合分析 end')

    analysis_result = {
        'rsi_analysis_date': data['rsi_trend'][1],
        'rsi1_data': data['rsi_trend'][0]['rsi_1']['data'].tolist(),
        'rsi1_slope': data['rsi_trend'][0]['rsi_1']['slope'],
        'rsi2_slope': data['rsi_trend'][0]['rsi_2']['slope'],
        'rsi3_slope': data['rsi_trend'][0]['rsi_3']['slope'],
        'rsi_strength': json.dumps(data['rsi_strength'][0]['rsi_1']['data'], ensure_ascii=False),
        'rsi_cross': json.dumps(data['rsi_cross'], ensure_ascii=False),
        'kdj_analysis_date': data['kdj_trend'][1],
        'kdj_data': data['kdj_trend'][0]['k']['data'].tolist(),
        'kdj_slope': data['kdj_trend'][0]['k']['slope'],
        'kdj_strength': json.dumps(data['kdj_strength'][0]['k']['data'], ensure_ascii=False),
        'kdj_cross': json.dumps(data['kdj_cross'], ensure_ascii=False),
        'kdj_head_bottom_head': bool(data['kdj_head_bottom'][0]['head']),
        'kdj_head_bottom_bottom': bool(data['kdj_head_bottom'][0]['bottom']),
        'macd_analysis_date': data['macd_trend'][1],
        'macd_data': data['macd_trend'][0]['macd']['data'].tolist(),
        'macd_slope': data['macd_trend'][0]['macd']['slope'],
        'macd_strength': json.dumps(data['macd_strength'][0]['macd']['data'], ensure_ascii=False),
        'ma5_slope': data['ma_trend'][0]['ma5']['slope'],
        'ma10_slope': data['ma_trend'][0]['ma10']['slope'],
        'ma20_slope': data['ma_trend'][0]['ma20']['slope'],
        'volume_slope': data['volume_trend'][0]['volume']['slope'],
        'trade':data['trade']
    }

    analysis_result_json = json.dumps(analysis_result, ensure_ascii=False,indent=4)
    # print(analysis_result_json)
    return analysis_result_json



#分析 1.趋势 2.强弱 3.金叉死叉 4.KDJ头底
