"""
静态评分器：JSON 格式合法性

检查 final_report 是否：
1. 可解析为合法 JSON
2. 包含必填字段 stock_details
3. stock_details 中每条记录含必填字段
4. 字段类型正确
"""

from typing import Any, Dict

REQUIRED_TOP_FIELDS = ["stock_details"]
REQUIRED_ITEM_FIELDS = ["name", "code", "price", "recommendation", "tp", "sl", "reason"]
VALID_RECOMMENDATIONS = {"买入", "观望", "卖出", "卖出/回避", "卖出-回避", "buy", "sell", "hold"}


def score_json_validity(report_json: Any) -> Dict:
    """
    返回:
        {
            "passed": bool,
            "value": int,        # 0 或 1 (该维度为二值)
            "details": {
                "parse_ok": bool,
                "has_stock_details": bool,
                "item_count": int,
                "field_issues": [...],
                "type_issues": [...]
            }
        }
    """
    details = {
        "parse_ok": False,
        "has_stock_details": False,
        "item_count": 0,
        "field_issues": [],
        "type_issues": [],
    }

    # 1. 是否为 dict
    if report_json is None:
        details["field_issues"].append("report_json 为 None")
        return {"passed": False, "value": 0, "details": details}

    if not isinstance(report_json, dict):
        details["field_issues"].append(f"report_json 不是 dict，类型为 {type(report_json).__name__}")
        return {"passed": False, "value": 0, "details": details}

    details["parse_ok"] = True

    # 2. 是否包含 stock_details
    stock_details = report_json.get("stock_details")
    if stock_details is None:
        details["field_issues"].append("缺少顶层字段 'stock_details'")
        return {"passed": False, "value": 0, "details": details}

    if not isinstance(stock_details, list):
        details["field_issues"].append(f"'stock_details' 不是 list，类型为 {type(stock_details).__name__}")
        return {"passed": False, "value": 0, "details": details}

    details["has_stock_details"] = True
    details["item_count"] = len(stock_details)

    if len(stock_details) == 0:
        details["field_issues"].append("stock_details 为空数组")
        return {"passed": False, "value": 0, "details": details}

    # 3. 逐条检查
    all_ok = True
    for i, item in enumerate(stock_details):
        if not isinstance(item, dict):
            details["type_issues"].append(f"stock_details[{i}] 不是 dict")
            all_ok = False
            continue

        for field in REQUIRED_ITEM_FIELDS:
            if field not in item:
                details["field_issues"].append(f"stock_details[{i}] 缺少字段 '{field}'")
                all_ok = False
            elif item[field] is None or item[field] == "":
                details["field_issues"].append(f"stock_details[{i}].{field} 为空")
                all_ok = False

        # 检查 recommendation 值是否合法
        rec = item.get("recommendation", "")
        if rec and rec not in VALID_RECOMMENDATIONS:
            details["field_issues"].append(
                f"stock_details[{i}].recommendation='{rec}'，不在 {VALID_RECOMMENDATIONS} 中"
            )
            all_ok = False

    return {
        "passed": all_ok,
        "value": 1 if all_ok else 0,
        "details": details,
    }
