import os
from langchain_openai import ChatOpenAI
from langchain_community.tools import DuckDuckGoSearchRun
from dotenv import load_dotenv

# 加载 .env 文件中的环境变量 (如果有)
load_dotenv()

# ============================================================
# 配置区域
# ============================================================

# 1. 获取 LLM 类型，默认为 'openai'
# 可选值: 'openai', 'deepseek', 'gemini'
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()

def get_llm_instance():
    
    """
    根据环境变量 LLM_PROVIDER 返回对应的大模型实例
    """
    print(f"--- 正在初始化模型: {LLM_PROVIDER} ---")

    # --- 方案 A: OpenAI (ChatGPT) ---
    if LLM_PROVIDER == "openai":
        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL_NAME", "gpt-4o"),
            temperature=0.5,
            # api_key 自动从环境变量 OPENAI_API_KEY 获取
        )

    # --- 方案 B: DeepSeek (深度求索) ---
    # DeepSeek API 完全兼容 OpenAI 格式，只需修改 base_url
    elif LLM_PROVIDER == "deepseek":
        return ChatOpenAI(
            model=os.getenv("DEEPSEEK_MODEL_NAME", "deepseek-chat"),
            temperature=0.5,
            openai_api_key=os.getenv("DEEPSEEK_API_KEY"),
            openai_api_base="https://api.deepseek.com", # DeepSeek 官方接口地址
        )

    # --- 方案 C: Google Gemini ---
    elif LLM_PROVIDER == "gemini":
        # 注意: 使用 Gemini 需要安装: pip install langchain-google-genai
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL_NAME", "gemini-1.5-flash"),
            temperature=0.5,
            google_api_key=os.getenv("GOOGLE_API_KEY"),
        )
    
    else:
        raise ValueError(f"不支持的模型提供商: {LLM_PROVIDER}")
    
def get_gemini_llm():
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(
        model="gemini-2.5-pro",
        temperature=0.5,
        google_api_key="AIzaSyA_9a_kohSl9NKOJW7quBle4bPGRqk_qKk",
    )
def get_deepseek_llm():
    return ChatOpenAI(
            model="deepseek-chat",
            temperature=0.5,
            openai_api_key="sk-33e626db43a848a396fdceaa0cfce9c9",
            openai_api_base="https://api.deepseek.com",
        )

def get_deepseek_v4_llm():
    return ChatOpenAI(
            model="deepseek-v4-pro",
            temperature=0.5,
            openai_api_key="sk-33e626db43a848a396fdceaa0cfce9c9",
            openai_api_base="https://api.deepseek.com",
        )

def get_deepseek_v4_llm_no_thinking():
    return ChatOpenAI(
            model="deepseek-v4-flash",
            temperature=0.5,
            openai_api_key="sk-33e626db43a848a396fdceaa0cfce9c9",
            openai_api_base="https://api.deepseek.com",
            model_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
        )


def get_deepseek_v4_flash_1m_llm():
    return ChatOpenAI(
            model="deepseek-v4-flash",
            temperature=0.5,
            openai_api_key="sk-33e626db43a848a396fdceaa0cfce9c9",
            openai_api_base="https://api.deepseek.com",
        )

def get_deepseek_v4_flash_1m_llm_no_thinking():
    return ChatOpenAI(
            model="deepseek-v4-flash",
            temperature=0.5,
            openai_api_key="sk-33e626db43a848a396fdceaa0cfce9c9",
            openai_api_base="https://api.deepseek.com",
            model_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
        )

def get_deepseek_llm_no_thinking():
    """关闭思考模式，用于多轮工具调用"""
    return ChatOpenAI(
            model="deepseek-v4-flash",
            temperature=0.5,
            openai_api_key="sk-33e626db43a848a396fdceaa0cfce9c9",
            openai_api_base="https://api.deepseek.com",
            model_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
        )
def get_doubao_llm():
    return ChatOpenAI(
            model="doubao-seed-2-0-pro-260215",
            temperature=0.5,
            openai_api_key="8b63344a-cbcc-43a5-b4d1-828f5948f195",
            openai_api_base="https://ark.cn-beijing.volces.com/api/v3",
        )

def get_doubao_llm_no_thinking():
    """思考模型关闭 thinking，用于多轮工具调用，避免 reasoning_content 回传报错"""
    return ChatOpenAI(
            model="doubao-seed-2-0-pro-260215",
            temperature=0.5,
            openai_api_key="8b63344a-cbcc-43a5-b4d1-828f5948f195",
            openai_api_base="https://ark.cn-beijing.volces.com/api/v3",
            model_kwargs={"extra_body": {"thinking": {"type": "disabled"}}},
        )
def get_llm_by_provider(provider: str):
    """
    根据 provider 名称返回对应的 LLM 实例
    可选值: 'doubao', 'deepseek', 'gemini'
    """
    provider = provider.lower() if provider else "deepseek-v4-pro"
    if provider == "gemini":
        return get_gemini_llm()
    elif provider == "deepseek-v4-pro":
        return get_deepseek_v4_llm()
    elif provider == "deepseek":
        return get_deepseek_llm()
    elif provider == "doubao":
        return get_doubao_llm()
    else:
        return get_deepseek_v4_llm()

# ============================================================
# 导出实例
# ============================================================

# 初始化 LLM
try:
    #llm = get_gemini_llm()
    llm= get_deepseek_llm()
except Exception as e:
    print(f"⚠️ 模型初始化失败: {e}")
    # 提供一个兜底或者是让程序报错退出，视需求而定
    llm = None

# 初始化搜索工具
search_tool = DuckDuckGoSearchRun()