"""
长春旅游知识库检索工具
功能：根据优化后的用户需求，从长春专属知识库中检索相关景点、美食、交通、住宿等信息
"""
import os
import json
from typing import Dict, Any, List
from langchain.tools import tool, ToolRuntime
from coze_coding_utils.runtime_ctx.context import new_context


def _load_knowledge_base() -> Dict[str, Any]:
    """加载长春旅游知识库"""
    workspace_path = os.getenv("COZE_WORKSPACE_PATH", "/workspace/projects")
    knowledge_path = os.path.join(workspace_path, "assets/changchun_travel_knowledge.json")
    
    try:
        with open(knowledge_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        # 如果知识库文件不存在，返回空结构
        return {
            "attractions": [],
            "restaurants": [],
            "transport": {"metro_lines": [], "light_rail": []},
            "seasonal_info": {},
            "accommodations": []
        }


def _filter_attractions_by_demand(knowledge: Dict[str, Any], demand: Dict[str, Any]) -> List[Dict[str, Any]]:
    """根据需求筛选景点"""
    all_attractions = knowledge.get("attractions", [])
    
    # 获取核心需求和偏好
    core_demand = demand.get("core_demand", [])
    preference = demand.get("preference", "大众休闲")
    season = demand.get("season", "四季")
    travel_days = demand.get("travel_days", 2)
    
    # 筛选逻辑
    filtered = []
    for attraction in all_attractions:
        # 检查是否适合当前需求
        suitable_for = attraction.get("suitable_for", [])
        
        # 优先匹配偏好的景点
        score = 0
        if preference in suitable_for:
            score += 3
        for demand_item in core_demand:
            if demand_item in suitable_for:
                score += 2
        
        # 季节性景点加分
        if season == "冬季" and "冰雪体验" in core_demand:
            if "冰雪" in attraction.get("name", "").lower() or "滑雪" in attraction.get("name", "").lower():
                score += 5
        elif season == "夏季" and "避暑" in str(core_demand):
            if "公园" in attraction.get("name", "").lower() or "森林" in attraction.get("name", "").lower():
                score += 5
        
        # 核心景点加分（伪满皇宫、净月潭等）
        name = attraction.get("name", "")
        if any(keyword in name for keyword in ["伪满皇宫", "净月潭", "长影世纪城", "世界雕塑园"]):
            score += 2
        
        filtered.append({"attraction": attraction, "score": score})
    
    # 按分数排序
    filtered.sort(key=lambda x: x["score"], reverse=True)
    
    # 根据天数返回景点数量（每天推荐2-3个景点）
    needed_count = travel_days * 3
    result = [item["attraction"] for item in filtered[:needed_count]]
    
    return result


def _filter_restaurants_by_demand(knowledge: Dict[str, Any], demand: Dict[str, Any]) -> List[Dict[str, Any]]:
    """根据需求筛选美食"""
    all_restaurants = knowledge.get("restaurants", [])
    
    budget = demand.get("budget", "中等（300-800元/天）")
    core_demand = demand.get("core_demand", [])
    travel_days = demand.get("travel_days", 2)
    
    # 预算映射
    budget_map = {
        "低预算(<300元/天)": 50,
        "中等（300-800元/天）": 80,
        "高预算(>800元/天)": 120
    }
    target_budget = budget_map.get(budget, 80)
    
    filtered = []
    for restaurant in all_restaurants:
        # 解析人均价格
        price_str = restaurant.get("average_price", "80元/人")
        try:
            price = int(''.join(filter(str.isdigit, price_str.split("元")[0])))
        except:
            price = 80
        
        # 预算评分
        score = 0
        if abs(price - target_budget) <= 20:
            score += 3
        elif abs(price - target_budget) <= 50:
            score += 2
        
        # 美食需求评分
        if "美食" in str(core_demand):
            score += 2
        
        filtered.append({"restaurant": restaurant, "score": score})
    
    # 按分数排序
    filtered.sort(key=lambda x: x["score"], reverse=True)
    
    # 根据天数返回餐厅数量（每天推荐2家餐厅）
    needed_count = travel_days * 2
    result = [item["restaurant"] for item in filtered[:needed_count]]
    
    return result


def _get_seasonal_tips(knowledge: Dict[str, Any], season: str) -> str:
    """获取季节性提示"""
    seasonal_info = knowledge.get("seasonal_info", {})
    season_data = seasonal_info.get(season.lower(), {})
    
    if not season_data:
        return f"{season}出行建议：根据当地天气做好防护，注意安全。"
    
    tips = season_data.get("tips", "")
    must_visit = season_data.get("must_visit", [])
    tags = season_data.get("tags", [])
    
    result = f"【{season}出行提示】\n"
    if tags:
        result += f"主题：{', '.join(tags)}\n"
    if must_visit:
        result += f"必游景点：{', '.join(must_visit)}\n"
    if tips:
        result += f"注意事项：{tips}\n"
    
    return result


def _filter_accommodations_by_budget(knowledge: Dict[str, Any], budget: str, travel_days: int) -> List[Dict[str, Any]]:
    """根据预算筛选住宿"""
    all_accommodations = knowledge.get("accommodations", [])
    
    filtered = []
    for accommodation in all_accommodations:
        price_range = accommodation.get("price_range", "")
        
        # 简单匹配预算
        score = 0
        if "低预算" in budget and "低预算" in price_range:
            score = 5
        elif "高预算" in budget and "高预算" in price_range:
            score = 5
        elif "中等" in budget and "中等" in price_range:
            score = 5
        
        filtered.append({"accommodation": accommodation, "score": score})
    
    # 按分数排序
    filtered.sort(key=lambda x: x["score"], reverse=True)
    
    # 返回前3个住宿推荐
    result = [item["accommodation"] for item in filtered[:3]]
    
    return result


@tool
def retrieve_travel_knowledge(optimized_demand_json: str, runtime: ToolRuntime = None) -> str:
    """
    根据优化后的用户需求，从长春专属知识库中检索相关旅游信息
    
    Args:
        optimized_demand_json: 优化后的需求JSON字符串，包含travel_days, core_demand, preference, budget, season等字段
    
    Returns:
        返回知识库检索结果，包含：
        - recommended_attractions: 推荐的景点列表（含门票、开放时间、适合人群、游玩时长、交通信息）
        - recommended_restaurants: 推荐的餐厅列表（含区域、人均、推荐菜、地址）
        - transport_info: 交通信息（地铁/轻轨线路）
        - seasonal_tips: 季节性出行提示
        - recommended_accommodations: 推荐的住宿列表（如需要）
        - knowledge_status: 知识库状态（如有信息缺失会提示）
    
    Example:
        Input: '{"travel_days": 2, "core_demand": ["景点推荐", "美食探店"], ...}'
        Output: 包含检索结果的JSON字符串
    """
    ctx = new_context(method="retrieve_travel_knowledge")
    
    try:
        # 解析需求JSON
        demand = json.loads(optimized_demand_json)
    except json.JSONDecodeError:
        return json.dumps({
            "error": "需求JSON格式错误，无法解析",
            "recommended_attractions": [],
            "recommended_restaurants": [],
            "transport_info": {},
            "seasonal_tips": "请提供正确的需求信息"
        }, ensure_ascii=False, indent=2)
    
    # 加载知识库
    knowledge = _load_knowledge_base()
    
    # 检查知识库是否为空
    if not knowledge.get("attractions"):
        return json.dumps({
            "error": "长春旅游知识库暂未加载，以下为参考信息",
            "recommended_attractions": [],
            "recommended_restaurants": [],
            "transport_info": {},
            "seasonal_tips": "知识库数据缺失，请稍后重试"
        }, ensure_ascii=False, indent=2)
    
    # 检索景点
    recommended_attractions = _filter_attractions_by_demand(knowledge, demand)
    
    # 检索美食
    recommended_restaurants = _filter_restaurants_by_demand(knowledge, demand)
    
    # 获取交通信息
    transport_info = knowledge.get("transport", {})
    
    # 获取季节性提示
    season = demand.get("season", "四季")
    seasonal_tips = _get_seasonal_tips(knowledge, season)
    
    # 如果需要住宿规划，检索住宿
    recommended_accommodations = []
    if "住宿规划" in demand.get("core_demand", []):
        budget = demand.get("budget", "中等（300-800元/天）")
        travel_days = demand.get("travel_days", 2)
        recommended_accommodations = _filter_accommodations_by_budget(knowledge, budget, travel_days)
    
    # 检查信息完整性
    knowledge_status = "✅ 长春旅游知识库检索完成"
    if not recommended_attractions:
        knowledge_status = "⚠️ 知识库中暂无匹配的景点信息"
    if not recommended_restaurants:
        knowledge_status += "，⚠️ 知识库中暂无匹配的美食信息"
    
    # 构建结果
    result = {
        "knowledge_status": knowledge_status,
        "recommended_attractions": recommended_attractions,
        "recommended_restaurants": recommended_restaurants,
        "transport_info": transport_info,
        "seasonal_tips": seasonal_tips,
        "demand_summary": {
            "travel_days": demand.get("travel_days", 2),
            "core_demand": demand.get("core_demand", []),
            "preference": demand.get("preference", "大众休闲"),
            "budget": demand.get("budget", "中等（300-800元/天）"),
            "season": season,
            "local_focus": demand.get("local_focus", [])
        }
    }
    
    # 如果需要住宿，添加到结果
    if recommended_accommodations:
        result["recommended_accommodations"] = recommended_accommodations
    
    return json.dumps(result, ensure_ascii=False, indent=2)
