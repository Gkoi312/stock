import json
import logging
from dataclasses import dataclass
from typing import List, Union, Any

# 模拟 LangChain 的返回对象结构
@dataclass
class MockResponse:
    content: Union[str, List[dict]]

def parse_gemini_response(response):
    try:
        # 1. 处理 [{'type': 'text', 'text': '...'}] 的结构
        if isinstance(response.content, list):
            raw_text = "".join([block['text'] for block in response.content if block.get('type') == 'text'])
        else:
            raw_text = response.content

        # 2. 清洗多余的 Markdown 标记
        clean_text = raw_text.strip()
        # 处理可能出现的 ```json ... ```
        if "```json" in clean_text:
            clean_text = clean_text.split("```json")[1].split("```")[0]
        elif "```" in clean_text:
            clean_text = clean_text.split("```")[1].split("```")[0]
        
        # 3. 最终解析
        data = json.loads(clean_text)
        return data.get("hot_topics", []), data.get("bad_topics", [])

    except Exception as e:
        print(f"❌ 解析失败: {e}")
        return [], []

# --- 测试部分 ---

# 构造你之前遇到的那种原始内容
mock_raw_content = [
    
        {'type': 'text', 'text': '{\n    "hot_topics": [\n        "人工智能与科技硬件",\n        "新能源汽车及出海产业链",\n        "国企改革与高股息板块",\n        "高端制造与自动化",\n        "平价消费与大众零售"\n    ],\n    "bad_topics": [\n        "传统房地产开发",\n        "地方城投相关金融板块",\n        "传统重工业与产能过剩板块",\n        "低端出口制造",\n        "传统线下实体零售"\n    ]\n}'
    }
]

# 创建模拟的 response 对象
test_response = MockResponse(content=mock_raw_content)

# 运行测试
good, bad = parse_gemini_response(test_response)

print("测试结果：")
print(f"捕捉热点: {good}")
print(f"风险预警: {bad}")