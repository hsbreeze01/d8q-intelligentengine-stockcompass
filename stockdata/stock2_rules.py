"""Stock2 daily rule evaluation on a frozen indicator payload."""
import json

def buy_advice_v2(data):
    hits, risks = [], []
    jdata = json.loads(data)
    #记录分析的日期
    result = {}
    adate = jdata['rsi_analysis_date']
    result['date'] = adate
    #趋势分析 MA5要求高的一点，rsi和macd可以降低，但是至少不能太差
    rsi_slope = jdata['rsi1_slope'] > -0.01 # and jdata['rsi2_slope'] > 0 and jdata['rsi3_slope'] > 0
    kdj_slope = jdata['kdj_slope'] > -0.01
    macd_slope = jdata['macd_slope'] > 0


    ma5_slope = jdata['ma5_slope'] > 0.01#如果是>0就作为好趋势，很容易陷入震荡区间买入，这个区间坚决不能买入的,至少用>0.01 1%作为趋势
    ma10_slope = jdata['ma10_slope'] > 0
    ma20_slope = jdata['ma20_slope'] > 0

    up_trends = sum([ma5_slope, rsi_slope, macd_slope])
    down_trends = 3 - up_trends

    #ma5的趋势向下时不建议购入
    result['trend'] = f"RSI Slope: {jdata['rsi1_slope']}, KDJ Slope: {jdata['kdj_slope']}, MACD Slope: {jdata['macd_slope']}, MA5 Slope: {jdata['ma5_slope']}, MA10 Slope: {jdata['ma10_slope']}, MA20 Slope: {jdata['ma20_slope']}"
    if up_trends >=3:#趋势看好
        result['trend_advice'] = "buy"
        result['trend_advice_comments'] = f"Ma5 、rsi 、macd 趋势指标预期向好，是买入时机"
        trend_advice = "buy"
    elif ma5_slope == False :
        result['trend_advice'] = "sell"
        result['trend_advice_comments'] = f"Ma5趋势指标预期向下，建议卖出"
        trend_advice = "sell"
    else:
        result['trend_advice'] = "hold"
        result['trend_advice_comments'] = "趋势不明朗，建议观望"
        trend_advice = "hold"

    #强弱分析
    #对rsi,kdj,macd的强弱进行分析，
    #在多方强时推荐买入，超强时如果持有股票推荐卖出，空方强推荐卖出，空方超强时推荐观望转折点买入
    rsi_strength = jdata['rsi1_data'][4][0] > 50
    kdj_strength = jdata['kdj_data'][4][0] > 50
    macd_strength = jdata['macd_data'][4][0] > -0.2

    rsi_super_strength = jdata['rsi1_data'][4][0] > 80
    kdj_super_strength = jdata['kdj_data'][4][0] > 80
    macd_super_strength = jdata['macd_data'][4][0] > 1

    rsi_weak = jdata['rsi1_data'][4][0] <= 50
    kdj_weak = jdata['kdj_data'][4][0] <= 50
    macd_weak = jdata['macd_data'][4][0] <= -0.2

    rsi_super_weak = jdata['rsi1_data'][4][0] < 20
    kdj_super_weak = jdata['kdj_data'][4][0] < 20
    macd_super_weak = jdata['macd_data'][4][0] < -1


    if rsi_super_strength or macd_super_strength:
        strength_advice = "sell"
        result['strength_advice'] = "sell"
        result['strength_advice_comments'] = "多超强-超买，如果持有股票，建议卖出"
    elif rsi_strength and macd_strength:
        strength_advice = "buy"
        result['strength_advice'] = "buy"
        result['strength_advice_comments'] = "多方强，推荐买入"
    elif rsi_super_weak and macd_super_weak:
        strength_advice = "hold"
        result['strength_advice'] = "hold"
        result['strength_advice_comments'] = "空超强-超卖，建议观望转折点"
    elif rsi_weak and macd_weak:
        strength_advice = "sell"
        result['strength_advice'] = "sell"
        result['strength_advice_comments'] = "空方强，推荐卖出"
    else:
        strength_advice = "hold"
        result['strength_advice'] = "hold"
        result['strength_advice_comments'] = "强弱不明朗，建议观望"

    #金叉死叉分析
    rsi_cross = "低位金叉" in jdata['rsi_cross']
    kdj_cross = "低位金叉" in jdata['kdj_cross']
    rsi_dead_cross = "高位死叉" in jdata['rsi_cross']
    kdj_dead_cross = "高位死叉" in jdata['kdj_cross']

    if rsi_cross or kdj_cross:
        cross_advice = "buy"
        result['cross_advice'] = "buy"
        result['cross_advice_comments'] = "低位金叉出现，推荐买入"
    elif rsi_dead_cross or kdj_dead_cross:
        cross_advice = "sell"
        result['cross_advice'] = "sell"
        result['cross_advice_comments'] = "高位死叉出现，推荐卖出"
    else:
        cross_advice = "hold"
        result['cross_advice'] = "hold"
        result['cross_advice_comments'] = "金叉死叉不明朗，建议观望"

    #kdj头底分析
    kdj_head = jdata['kdj_head_bottom_head']
    kdj_bottom = jdata['kdj_head_bottom_bottom']
    head_bottom_advice =''

    if kdj_head:
        head_bottom_advice = "sell"
        result['kdj_head_advice'] = "sell"
        result['kdj_head_comments'] = "KDJ头部出现，推荐卖出"

    if kdj_bottom:
        head_bottom_advice = "buy"
        result['kdj_bottom_advice'] = "buy"
        result['kdj_bottom_comments'] = "KDJ底部出现，推荐买入"

    #分析3天的数据
    trade_records = [record for key, record in sorted(jdata['trade'].items(), reverse=False)]
    # Guard: need at least 3 trade records for 3-day analysis
    if len(trade_records) < 3:
        result["buy_advice"] = "insufficient_data"
        result["buy_star"] = 0
        analysis_result_json = json.dumps(result, ensure_ascii=False, indent=4)
        return 0, 0, analysis_result_json

    record_today = trade_records[-1]
    record_yesterday = trade_records[-2]
    record_before_yesterday = trade_records[-3]




    purchase_signal = False
    # 倒序遍历trade_records，查找是否存在5, 10, 20日的买入信号
    for record in reversed(trade_records[:-1]):
        if record['buy_signal_ma5'] == '买入信号' or record['buy_signal_ma10'] == '买入信号' or record['buy_signal_ma20'] == '买入信号':
            purchase_signal = True
            break

    buy_star = 0 # 按位来看（用int拼装） 低4位置是辅助位0000 高位位买入位 111111 （高位+低位拼装出buystar）
    stars = 0
    # 思路1的代码实现 -- 顺势而为
    # 1.必须多方力量强（超强不买） 2.MA的趋势必须多头向上
    #4.连续2天放量上涨（今天比昨天量高 高0.3 倍至少、活跃度也高、并且不是低开高走 -- 低开有可能回调，也有可能是下跌的开始）
    if (purchase_signal and trend_advice == 'buy' and strength_advice == 'buy' and record_today['volume'] > record_yesterday['volume']*0.8
        and record_today['turnover_rate'] > record_yesterday['turnover_rate']*0.8
        and record_today['open'] >= record_yesterday['open']
        and record_today['close'] > record_today['open']):
        # and record_yesterday['close'] > record_yesterday['open']):
        #3.股价收盘在连续3天5日线以上，尤其20日线
        #当必选择条件满足（趋势和状态都好但不一定是低位，买入点尽量低，因此需要让转折点起效果） 和 转折点（股价从m5穿过） 单一满足，是买入信号
        result['summary_advice_1'] = 'MA5 趋势向好 、 多方力量强 、连续2日量价齐升 、今日开盘高于昨日收盘'
        if '支撑' in record_today['judge_ma5']:
            result['summary_advice_1'] = f"连续1日MA5支撑，建议买入 ++++"
            buy_star += 10000
            hits.append("ma5_support_1")
            stars += 1
            if '支撑' in record_yesterday['judge_ma5']:
                result['summary_advice_1'] = f"连续2日MA5支撑，建议买入 ++++"
                buy_star += 100000
                hits.append("ma5_support_2")
                stars += 1
                if '支撑' in record_before_yesterday['judge_ma5']:
                    result['summary_advice_1'] = f"连续3日MA5支撑，建议买入 ++++"
                    buy_star += 1000000
                    hits.append("ma5_support_3")
                    stars += 1

        result['summary_advice_2'] = ''
        if '支撑' in record_today['judge_ma20']:
            result['summary_advice_2'] += f" 今日有20日支撑"
            buy_star += 20000000
            hits.append("ma20_support")
            stars += 1

        # result['summary_advice_3'] = ''
        result['summary_advice_4'] = f"【思路1 顺势而为】辅助判断:"
        if head_bottom_advice == 'buy':
            buy_star += 10
            hits.append("kdj_bottom")
            stars += 1
            result['summary_advice_4'] += f" [KDJ底部出现] "

        if cross_advice == 'buy':
            buy_star += 1
            hits.append("bottom_cross")
            stars += 1
            result['summary_advice_4'] += f" [底部金叉出现] "

        result['summary_advice_4'] += f" 买入推荐指数 {buy_star} 累计好运{stars}"
    pass

    #特殊的判定逻辑，未看股价情况（有可能当日其实是跌的或者有其他情况）
    result['summary_advice_8'] = ''
    if 'buy_signal_boll' in record_today and record_today['buy_signal_boll'] == '买入信号':
        result['summary_advice_8'] = f"boll站上mid,建议买入"
        buy_star += 300000000
        hits.append("boll_middle_break")

    #思路2的代码实现 -- 逆势买入 （依赖人判断，不做自动化买入动作）
    #如果存在十字星是反转信号
    cross = False
    if 'judge_cross' in record_today and '十字星' in record_today['judge_cross']:
        print(f"{adate}: 十字星，反转信号")
        result['cross_change'] = f"{adate}: 十字星，反转信号"
        if buy_star > 0:
            buy_star = -1 #如果存在十字星且在上升通道决策购买，取消购买
            risks.append("cross")

        cross = True

    result['summary_advice_5'] = ''
    if 'judge_low' in record_today and '创新低' in record_today['judge_low'] and '背离' in record_today['judge_low']:
        # print(f"{adate}: 新低背离，反转信号")
        result['low_change'] = f"{adate}: 新低背离，反转信号"
        if cross:
            result['low_change'] = f"{adate}:新低背离，反转信号，十字星出现，是买入信号"
            result['summary_advice_5'] = '出现低位十字星，为反转信号，可以考虑买入'
            buy_star += 1000 #作为购买的辅助参数
            hits.append("low_divergence_cross")

    if 'judge_high' in record_today and '创新高' in record_today['judge_high'] and '背离' in record_today['judge_high']:
        # print(f"{adate}: 新高背离，反转信号")
        result['high_change'] = f"{adate}: 新高背离，反转信号"
        if cross:
            result['high_change'] = f"{adate}: 新高背离，反转信号，十字星出现，是卖出信号"
            buy_star = -1
            risks.append("high_divergence")

    #如果close是在boll上轨，是卖出信号，此时不建议买入，因此购买取消
    result['summary_advice_6'] = ''
    if 'sell_signal_boll' in record_today and record_today['sell_signal_boll'] == '卖出信号':
        # print(f"boll上轨 取消交易")
        result['summary_advice_6'] = f"{adate}: boll上轨 取消交易"
        buy_star = -1
        risks.append("boll_upper")

    result['summary_advice_7'] = ''
    if 'sell_signal_volume' in record_today and record_today['sell_signal_volume'] == '卖出信号':
        print(f"volume卖出信号 取消交易")
        result['summary_advice_7'] = f"{adate}: volume卖出信号 取消交易"
        buy_star = -1
        risks.append("volume_sell")

    # 判断上影线和下影线
    upper_shadow = record_today['high'] - max(record_today['open'], record_today['close'])
    lower_shadow = min(record_today['open'], record_today['close']) - record_today['low']
    body_length = abs(record_today['open'] - record_today['close'])

    #涨
    result['summary_advice_9'] = ''
    if record_today['close'] > record_today['open']:
        if lower_shadow > body_length and lower_shadow > upper_shadow:
            result['summary_advice_9'] = f"下影线大于实体和上影线，如果当前价格是近期低位，对价格有支撑，利多"
        #如果上面的条件成立，但是上影线大于实体，仍然按照有风险进行判定
        if upper_shadow > body_length:
            result['summary_advice_9'] = f"上影线大于于实体，如果当前价格是近期高位，会受到空方打压，注意反转信号，可能存在风险"
    else :
        if upper_shadow > body_length:
            result['summary_advice_9'] = f"上影线大于于实体，且下跌，证明空方力量强，建议卖出"


    #遍历trade_records，求ma5, ma10, ma20的平均值，并且根据这3个数据判断当前是否在震荡区间，如果在则不建议买入
    ma5_avg = sum([record['ma5'] for record in trade_records]) / len(trade_records)
    ma10_avg = sum([record['ma10'] for record in trade_records]) / len(trade_records)
    ma20_avg = sum([record['ma20'] for record in trade_records]) / len(trade_records)

    #根据平均值的差距百分比，判断是否在震荡区间，目前暂时判断2%以内的波动为震荡区间
    result['summary_advice_10'] = ''
    if abs((ma5_avg - ma10_avg) / ma5_avg) < 0.01 and abs((ma5_avg - ma20_avg) / ma5_avg) < 0.01:
        result['summary_advice_10'] = '当前处于震荡区间，建议持有或卖出'

    analysis_result_json = json.dumps(result, ensure_ascii=False,indent=4)

    buy_count = buy_star #analysis_result_json.count("买入")
    sell_count = analysis_result_json.count("卖出")

    result.update(rule_hits=hits, risk_flags=risks)
    return buy_count, sell_count, json.dumps(result, ensure_ascii=False, indent=4)
