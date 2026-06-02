# 评测问题记录

## 记录一：TP/SL 方向判断 Bug

**发现时间**：2026-05-31  
**发现方式**：case_002 中兴通讯评测，factual_consistency 静态检查误报  
**严重程度**：高（直接导致合法输出被判 0 分）

### 现象

Agent 推荐"卖出"中兴通讯，TP(止盈)=34.60、SL(止损)=38.80。对卖出操作而言这是完全合理的——跌到 34.60 止盈离场，涨破 38.80 止损出局。

但评分器报了错：
```
tp=34.6 <= price=36.72，止盈位不应低于当前价格
sl=38.8 >= price=36.72，止损位不应高于当前价格
```

### 根因

`factual_consistency.py` 的 `_static_check` 中 TP/SL 校验隐式假设 `recommendation="买入"`：

```python
# 修复前：只认一种方向
if tp_val <= price_val:
    → 报错 "止盈位不应低于当前价格"
if sl_val >= price_val:
    → 报错 "止损位不应高于当前价格"
```

对卖出操作，TP 应该是低于当前价（跌了才赚），SL 应该是高于当前价（涨破就认赔）。

### 修复

加入方向判断：

```
买入: TP > Price > SL   （止盈在上，止损在下）
卖出: TP < Price < SL   （止盈在下，止损在上）
```

### 影响范围

只改了 `eval/scorers/factual_consistency.py` 的 `_static_check` 函数，不影响其他 scorer。

---

## 记录二：LLM 最终报告精度衰减

**发现时间**：2026-05-31  
**发现方式**：case_002 中兴通讯评测，LLM 审计检出两处事实错误  
**严重程度**：中（LLM 的通病，需在 prompt 层持续对抗）

### 现象

Agent 最终报告有两处与 fixture 数据不符：

| Agent 最终报告 | 技术分析节点输出 | Fixture 实际 | 定性 |
|---|---|---|---|
| "MACD于**零轴下方**死叉" | "DIF与DEA在**零轴附近**粘合" ✅ | DIF=0.0316（零轴上方） | 最终报告把"附近"写成了"下方"，正负号丢了 |
| "布林带**开口向下**" | 未明确描述方向 | 带宽 5.26→5.18，收口 | 凭价格走势的感觉替代了带宽计算 |

### 链路上的精度衰减

```
Fixture 数据 ──→ 技术分析节点 ──→ 最终报告
  DIF=0.0316      "零轴附近" ✓      "零轴下方" ✗
                                   （从准确→模糊→错误）
```

中间节点是对的，最终环节 LLM 写结论时自己"概括"偏差了。

### 处理思路

这是 LLM 常见问题——在最终输出时追求流畅表述而牺牲了数值精度。

可行的缓解手段（待实施）：
- 在 report 生成 prompt 里加约束："引用技术指标时必须写出具体数值，不可用模糊方向词替代"
- 或者在 judge prompt 里让 battle 裁判也核对最终报告的指标数值
- 最可靠的做法：report 的指标段由代码模板生成而非 LLM 自由发挥

---

## 记录三：代码清理

**时间**：2026-05-31  
**类型**：代码质量

### 删除的无用文件

- `eval/__init__.py` — 空文件
- `eval/scripts/__init__.py` — 只有一行注释

### 合并的重复代码

**LLM JSON 解析**：4 个评分器（factual_consistency、debate_quality、reasoning_coherence、conclusion_plausibility）各有一份相同的 Markdown 围栏剥离 + json.loads 逻辑（5 行）。提取为 `scorers/__init__.py` 中的 `parse_llm_json()`，4 个 scorer 改为一行调用。

**错误记录模板**：`runner.py` 中两处相同的 13 行错误记录 dict 字面量。提取为 `_make_error_record()` 函数。
