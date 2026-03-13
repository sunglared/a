"""
用户需求提示词优化工具
功能：从用户输入中提取结构化信息，补全默认值，进行长春本地场景适配，生成标准化指令
"""
import os
import json
from datetime import datetime
from typing import Dict, Any
from langchain.tools import tool, ToolRuntime
from langchain_openai import ChatOpenAI
from coze_coding_utils.runtime_ctx.context import new_context


def _get_current_season() -> str:
    """根据当前月份确定季节"""
    month = datetime.now().month
    if month in [11, 12, 1, 2]:
        return "冬季"
    elif month in [6, 7, 8]:
        return "夏季"
    elif month in [3, 4, 5]:
        return "春季"
    else:
        return "秋季"


def _get_text_content(content: str | list) -> str:
    """安全地提取文本内容"""
    if isinstance(content, str):
        return content
    elif isinstance(content, list):
        if content and isinstance(content[0], str):
            return " ".join(content)
        else:
            return " ".join(item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text")
    return str(content)


def _validate_and_fix_json(json_str: str) -> Dict[str, Any]:
    """验证并修复JSON，确保结构完整"""
    try:
        data = json.loads(json_str)
    except json.JSONDecodeError:
        # 如果JSON解析失败，返回默认结构
        data = {
            "travel_days": 2,
            "core_demand": ["景点推荐", "本地美食"],
            "preference": "大众休闲",
            "budget": "中等（300-800元/天）",
            "season": _get_current_season(),
            "local_focus": ["东北文化"],
            "clear_instruction": "基于长春市旅游专属知识库，生成2天长春旅游规划"
        }
    
    # 校验必填字段
    required_fields = ["travel_days", "core_demand", "preference", "budget", "season", "local_focus", "clear_instruction"]
    for field in required_fields:
        if field not in data:
            if field == "travel_days":
                data[field] = 2
            elif field == "core_demand":
                data[field] = ["景点推荐", "本地美食"]
            elif field == "preference":
                data[field] = "大众休闲"
            elif field == "budget":
                data[field] = "中等（300-800元/天）"
            elif field == "season":
                data[field] = _get_current_season()
            elif field == "local_focus":
                data[field] = ["东北文化"]
            elif field == "clear_instruction":
                data[field] = f"基于长春市旅游专属知识库，生成{data.get('travel_days', 2)}天长春旅游规划"
    
    # 校验travel_days范围
    if not isinstance(data["travel_days"], int) or data["travel_days"] < 1:
        data["travel_days"] = 2
    elif data["travel_days"] > 7:
        data["travel_days"] = 7
    
    # 校验core_demand是列表
    if not isinstance(data["core_demand"], list):
        data["core_demand"] = ["景点推荐", "本地美食"]
    
    return data


@tool
def optimize_user_demand(user_input: str, runtime: ToolRuntime = None) -> str:
    """
    优化用户旅游需求，提取结构化信息并进行长春本地场景适配
    
    Args:
        user_input: 用户的原始旅游需求（自然语言）
    
    Returns:
        返回优化后的结构化JSON字符串，包含：
        - travel_days: 出行天数（1-7天）
        - core_demand: 核心需求列表（景点推荐/美食探店/住宿规划/交通指引/亲子出行/情侣打卡/小众避坑/性价比优先/冰雪体验/避暑徒步）
        - preference: 出行偏好（亲子友好/情侣浪漫/小众深度/性价比优先/文化研学/冰雪娱乐/户外徒步/大众休闲）
        - budget: 预算范围（低预算/中等预算/高预算）
        - season: 出行季节（春夏秋冬）
        - local_focus: 本地焦点标签（基于长春特色）
        - clear_instruction: 清晰的标准化指令，用于调用知识库生成方案
    
    Example:
        Input: "我要去长春玩3天，推荐好玩的地方和好吃的"
        Output: 包含优化后需求的JSON字符串
    """
    ctx = new_context(method="optimize_user_demand")
    
    # 获取API密钥和base_url
    api_key = os.getenv("COZE_WORKLOAD_IDENTITY_API_KEY")
    base_url = os.getenv("COZE_INTEGRATION_MODEL_BASE_URL")
    
    # 初始化LLM
    llm = ChatOpenAI(
        model="doubao-seed-1-6-251015",
        api_key=api_key,
        base_url=base_url,
        temperature=0.3,  # 降低温度，确保结构稳定
        timeout=60
    )
    
    # 获取当前季节
    current_season = _get_current_season()
    
    # 构建提示词
    prompt = f"""你是长春旅游需求分析专家，请从用户输入中提取旅游需求信息，并进行结构化和长春本地场景适配。

【用户输入】
{user_input}

【任务要求】
1. 提取以下字段，缺失时自动补全默认值：
   - travel_days: 出行天数（默认2天，范围1-7天）
   - core_demand: 核心需求（默认["景点推荐","本地美食"]，可选：景点推荐/美食探店/住宿规划/交通指引/亲子出行/情侣打卡/小众避坑/性价比优先/冰雪体验/避暑徒步）
   - preference: 出行偏好（默认"大众休闲"，可选：亲子友好/情侣浪漫/小众深度/性价比优先/文化研学/冰雪娱乐/户外徒步）
   - budget: 预算范围（默认"中等（300-800元/天）"，可选：低预算(<300元/天)/中等预算/高预算(>800元/天)）
   - season: 出行季节（默认当前季节为"{current_season}"）
   - local_focus: 本地焦点（根据季节和需求生成，如冬季关联"冰雪体验"，夏季关联"避暑徒步"）

2. 长春本地场景强制适配：
   - 所有内容必须关联长春专属元素（伪满皇宫、净月潭、长影世纪城、东北菜等）
   - 禁止推荐长春以外的任何点位
   - 根据季节自动添加标签（冬季强制"冰雪体验"，夏季强制"避暑徒步"）

3. 生成清晰的标准化指令（clear_instruction）：
   - 格式："基于长春市旅游专属知识库，生成X天[偏好]旅游规划，每日行程含核心景点（标注门票、开放时间、适合人群、游玩时长）、特色餐厅（标注区域、人均、推荐菜），交通优先地铁/轻轨，[其他注意事项]"
   - 指令必须能够精准调用知识库

【输出要求】
- 仅输出JSON格式，不要有任何其他文字
- JSON必须包含以下字段：travel_days, core_demand, preference, budget, season, local_focus, clear_instruction
- 所有值必须符合上述约束

【示例输出】
{{
  "travel_days": 3,
  "core_demand": ["景点推荐", "美食探店", "亲子出行"],
  "preference": "亲子友好",
  "budget": "中等（300-800元/天）",
  "season": "冬季",
  "local_focus": ["冰雪体验", "亲子友好"],
  "clear_instruction": "基于长春市旅游专属知识库，生成3天亲子友好冬季旅游规划，每日行程含核心景点（标注门票、开放时间、适合年龄、游玩时长）、特色餐厅（标注区域、人均、推荐菜），交通优先地铁/轻轨，避开人流高峰，补充亲子出行注意事项"
}}

现在请分析用户输入并输出JSON："""

    try:
        # 调用LLM进行需求提取
        response = llm.invoke(prompt)
        json_str = _get_text_content(response.content).strip()
        
        # 清理可能的前后缀
        if "```json" in json_str:
            json_str = json_str.split("```json")[1].split("```")[0].strip()
        elif "```" in json_str:
            json_str = json_str.split("```")[1].split("```")[0].strip()
        
        # 验证并修复JSON
        data = _validate_and_fix_json(json_str)
        
        # 转换为字符串返回
        return json.dumps(data, ensure_ascii=False, indent=2)
    
    except Exception as e:
        # 出错时返回默认结构
        default_data = {
            "travel_days": 2,
            "core_demand": ["景点推荐", "本地美食"],
            "preference": "大众休闲",
            "budget": "中等（300-800元/天）",
            "season": current_season,
            "local_focus": ["东北文化"],
            "clear_instruction": f"基于长春市旅游专属知识库，生成2天大众休闲{current_season}旅游规划，每日行程含核心景点（标注门票、开放时间、适合人群、游玩时长）、特色餐厅（标注区域、人均、推荐菜），交通优先地铁/轻轨"
        }
        return json.dumps(default_data, ensure_ascii=False, indent=2)
