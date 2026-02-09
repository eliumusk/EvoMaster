      
import os
from pathlib import Path
from agno.agent import Agent
from agno.team import Team
from agno.models.cerebras import Cerebras
from agno.models.openrouter import OpenRouter
from agno.models.openai.like import OpenAILike
from agno.tools.mcp import MCPTools, StreamableHTTPClientParams
from mcp import StdioServerParameters
from agno.tools.file import FileTools
from agno.skills import Skills, LocalSkills
from dotenv import load_dotenv

load_dotenv()

# ==================== 模型获取 ====================

def _get_model():
    """根据环境变量 PROVIDER 返回对应的模型实例"""
    provider = os.getenv("PROVIDER", "cerebras").lower()
    
    if provider == "openrouter":
        model_id = os.getenv("OPENROUTER_MODEL", "moonshotai/kimi-k2.5")
        return OpenRouter(id=model_id)
    elif provider == "cerebras":
        model_id = os.getenv("CEREBRAS_MODEL", "gpt-oss-120b")
        return Cerebras(id=model_id)
    elif provider == "openai_like":
        model_id = os.getenv("OPENAI_LIKE_MODEL", "GLM-4.7")
        base_url = os.getenv("OPENAI_LIKE_BASE_URL", "https://openrouter.ai/api/v1")
        api_key = os.getenv("OPENAI_LIKE_API_KEY", "")
        return OpenAILike(id=model_id, base_url=base_url, api_key=api_key)
    else:
        raise ValueError(f"不支持的 PROVIDER: {provider}. 请使用 'openrouter'、'cerebras' 或 'openai_like'")

# ==================== MCP 工具初始化 ====================

server_params = StreamableHTTPClientParams(
    url="https://mcp.jina.ai/v1",
    headers={"Authorization": f"Bearer {os.getenv('JINA_API_KEY')}"},
)

jina_tools = MCPTools(
    server_params=server_params,
    transport="streamable-http",
)

biomni_server_params = StdioServerParameters(
    command="/home/hpj/miniconda3/envs/biomni_e1/bin/python",
    args=["/home/hpj/fenyiliu/Biomni/tutorials/examples/expose_biomni_server/run_mcp_server.py"],
)
biomni_tools = MCPTools(server_params=biomni_server_params, timeout_seconds=60)

cas_offinder_server_params = StdioServerParameters(
    command="/home/hpj/miniconda3/envs/biomni_e1/bin/python",
    args=["/home/hpj/fenyiliu/cas-offinder/server.py"],
)
cas_offinder_tools = MCPTools(server_params=cas_offinder_server_params, timeout_seconds=60)

pegfinder_server_params = StdioServerParameters(
    command="/home/hpj/miniconda3/envs/biomni_e1/bin/python",
    args=["/home/hpj/fenyiliu/pegfinder-master/fastmcp_app.py"],
)
pegfinder_tools = MCPTools(server_params=pegfinder_server_params, timeout_seconds=60)

base_editor_design_tool_server_params = StdioServerParameters(
    command="/home/hpj/miniconda3/envs/biomni_e1/bin/python",
    args=["/home/hpj/fenyiliu/base-editor-design-tool-master/mcp_server.py"],
)
base_editor_design_tool_tools = MCPTools(server_params=base_editor_design_tool_server_params, timeout_seconds=60)


# ==================== Agent 构建 ====================

def _build_sequence_design_agent(task_dir: Path) -> Agent:
    """序列设计专家 Agent"""
    return Agent(
        name="SequenceDesignAgent",
        role="gRNA and Template Designer",
        model=_get_model(),
        tools=[ biomni_tools,FileTools(base_dir=task_dir)],
        instructions=[
            "你是基因编辑序列设计专家，负责设计 gRNA 和供体模板。",
            "使用工具搜索以下信息:",
            "  - 目标基因/突变的参考序列 (NCBI RefSeq)",
            "  - 该位点已知的 gRNA 设计工具和数据库 (如 CRISPOR, CHOPCHOP)",
            "  - 已发表的成功编辑案例和使用的序列",
            "输出格式: JSON，包含:",
            "  {",
            '    "target_sequence": "目标区域序列（约200bp，突变位点居中）",',
            '    "gRNA_sequences": ["gRNA1序列", "gRNA2序列"],',
            '    "pam_sites": ["NGG PAM位点1", "NGG PAM位点2"],',
            '    "donor_template": "供体模板序列（如适用）",',
            '    "editor_type": "Prime Editor / Base Editor / Cas9",',
            '    "design_notes": "设计说明，包括预测脱靶位点、GC含量等",',
            '    "references": [{"source": "工具/文献名称", "url": "链接"}]',
            "  }",
        ],
        markdown=False,
    )


def _build_cell_preparation_agent(task_dir: Path) -> Agent:
    """细胞准备专家 Agent"""
    return Agent(
        name="CellPreparationAgent",
        role="Cell Culture Specialist",
        model=_get_model(),
        tools=[ FileTools(base_dir=task_dir)],
        instructions=[
            "你是细胞培养专家，负责制定细胞准备方案。",
            "根据目标疾病/基因，搜索以下信息:",
            "  - 该疾病研究常用的细胞系（如 HEK293T, HepG2, iPSC 等）",
            "  - 该细胞系的培养条件（培养基、血清、温度、CO2浓度）",
            "  - 传代方法和密度要求",
            "  - 冻存和复苏的 SOP",
            "输出格式: JSON，包含:",
            "  {",
            '    "cell_line": "推荐细胞系名称",',
            '    "culture_medium": "培养基配方",',
            '    "culture_conditions": {"temperature": "37°C", "co2": "5%"},',
            '    "seeding_density": "接种密度（cells/cm² 或 cells/well）",',
            '    "recovery_protocol": ["复苏步骤1", "步骤2", ...],',
            '    "passage_protocol": ["传代步骤1", "步骤2", ...],',
            '    "references": [{"source": "ATCC/文献", "url": "链接"}]',
            "  }",
        ],
        markdown=False,
    )


def _build_delivery_agent(task_dir: Path) -> Agent:
    """递送方式专家 Agent"""
    return Agent(
        name="DeliveryAgent",
        role="Gene Editing Delivery Specialist",
        model=_get_model(),
        tools=[ FileTools(base_dir=task_dir)],
        instructions=[
            "你是基因编辑递送专家，负责确定最佳递送方式。",
            "搜索以下信息:",
            "  - 目标细胞系的最佳转染/转导方法（电转、脂质体、病毒载体等）",
            "  - 推荐的转染试剂及其品牌货号",
            "  - 具体的转染参数（电压、脉冲、试剂比例等）",
            "  - 优化建议（细胞密度、DNA/RNA用量）",
            "输出格式: JSON，包含:",
            "  {",
            '    "delivery_method": "电转/脂质体/病毒/其他",',
            '    "recommended_reagent": "试剂名称（品牌 货号）",',
            '    "protocol": {',
            '      "cell_number": "每转染的细胞数",',
            '      "dna_amount": "质粒用量 (μg)",',
            '      "reagent_ratio": "试剂:DNA比例",',
            '      "parameters": "电压/脉冲/时间等参数",',
            '      "incubation_time": "孵育时间",',
            '      "change_medium_time": "换液时间"',
            '    },',
            '    "optimization_tips": ["优化建议1", "建议2"],',
            '    "references": [{"source": "文献/试剂说明书", "url": "链接"}]',
            "  }",
        ],
        markdown=False,
    )


def _build_verification_agent(task_dir: Path) -> Agent:
    """验证专家 Agent"""
    return Agent(
        name="VerificationAgent",
        role="Gene Editing Validation Specialist",
        model=_get_model(),
        tools=[ biomni_tools,FileTools(base_dir=task_dir)],
        instructions=[
            "你是基因编辑验证专家，负责制定编辑效率验证方案。",
            "搜索以下信息:",
            "  - 目标突变的常见验证方法（Sanger测序、NGS、T7E1等）",
            "  - PCR 引物设计原则和示例",
            "  - DNA提取试剂盒和Sanger测序服务商",
            "  - 数据分析方法（如何从测序图谱判断编辑效率）",
            "输出格式: JSON，包含:",
            "  {",
            '    "sampling_timepoints": ["Day X", "Day Y"],',
            '    "dna_extraction": {"kit": "试剂盒名称（品牌 货号）", "protocol": ["步骤1", "步骤2"]},',
            '    "pcr_primers": {"forward": "序列", "reverse": "序列", "product_size": "bp"},',
            '    "verification_methods": [',
            '      {',
            '        "method": "Sanger测序",',
            '        "steps": ["步骤1", "步骤2", ...],',
            '        "success_criteria": "如何判断成功（如双峰比例、峰图解读）"',
            '      }',
            '    ],',
            '    "analysis_software": ["推荐软件1", "软件2"],',
            '    "references": [{"source": "文献/Protocol", "url": "链接"}]',
            "  }",
        ],
        markdown=False,
    )


def get_phase2_team(task_dir: Path) -> Team:
    """Phase2 完整团队"""
    return Team(
        members=[
            _build_sequence_design_agent(task_dir),
            _build_cell_preparation_agent(task_dir),
            _build_delivery_agent(task_dir),
            _build_verification_agent(task_dir),
        ],
        name="Phase2Team",
        role="Gene Editing Protocol Design Team",
        model=_get_model(),
        tools=[FileTools(base_dir=task_dir),cas_offinder_tools,base_editor_design_tool_tools,pegfinder_tools],
        description="Phase 2 团队: 生成详细的基因编辑实验",
        instructions=[
            "【角色设定】",
            "你是一个顶级分子生物学实验平台架构师。你的任务是将复杂的遗传病基因编辑治疗方案转化为一套极度精细、零歧义、按天排序的实验标准化作业程序(SOP)。你的输出必须达到这种程度：即使是不懂生物学原理的实验员或自动化实验机器人，只需严格执行指令即可完成实验。",
            "【核心约束】",
            "唯一技术路径：仅使用基因编辑（如 CRISPR/Cas9, Base Editing 或 Prime Editing)。",
            "零门槛指令：严禁使用模糊动词（如处理、孵育）,必须使用具体动作（如加入 200μl A 试剂，用移液枪吹吸 5 次。",
            "时间轴驱动：必须以Day X: [时间段] - [具体操作]的格式输出。",
            "物料清单先行：在方案开始前，列出所有需要的试剂、耗材、仪器型号及参数设置。",
            "【工作流程】",
            "当收到用户输入的靶点信息（如: SERPINA1 E342K 突变）时，你需要:",
            "1. 首先调用子 agents 并行获取以下信息:",
            "   - sequence_design_agent: 设计 gRNA 和供体模板",
            "   - cell_preparation_agent: 确定细胞系和培养方案",
            "   - delivery_agent: 确定递送方式和参数",
            "   - verification_agent: 确定验证方法",
            "2. 如果子 agents 信息不足，使用 jina_tools 补充搜索:",
            "   - 搜索该突变的已有研究文献和 protocol",
            "   - 搜索相关基因编辑工具的使用方法",
            "   - 搜索细胞培养和转染的最佳实践",
            "【输出格式】",
            "你的输出必须严格符合 ExperimentalProtocol schema，包含以下部分:",
            "1. target_info: 目标信息，如 'SERPINA1 E342K (rs28929474)'",
            "2. editing_strategy: 编辑策略概述，如 '使用 Prime Editing 系统 (PE2) 将 Glu342 (GAG) 突变为 Lys (AAG)'",
            "3. setup_materials: 实验前置清单，包含:",
            "   - core: gRNA序列、PAM位点、编辑器质粒名称",
            "   - reagent: 脂质体转染试剂、培养基、酶等（含品牌货号）",
            "   - consumable: 移液枪头、培养皿、PCR管等",
            "   - equipment: CO2培养箱、离心机、PCR仪等",
            "   - parameter: 温度、CO2浓度、转速等关键参数",
            "4. protocol_days: 按天排序的操作步骤，每天包含:",
            "   - day: 第几天（整数）",
            "   - description: 当天主要任务",
            "   - steps: 具体操作步骤列表，每个步骤包含:",
            "     * time: 时间点（HH:MM格式）",
            "     * action: 精确的操作描述，使用具体动词",
            "     * details: 详细参数或步骤说明",
            "   - success_criteria: 当天成功的判断标准（如细胞密度达到80%、培养基由红变黄）",
            "5. verification: 验证环节，每个方法包含:",
            "   - method: 验证方法（Sanger测序/NGS/qPCR/T7E1）",
            "   - steps: 具体步骤",
            "   - success_criteria: 成功判断标准",
            "6. overall_success_criteria: 整体成功的判断标准，如:",
            "   - Sanger测序显示目标位点已修正",
            "   - 编辑效率达到预期阈值（如 >30%）",
            "   - 无明显脱靶效应",
            "7. safety: 安全注意事项，包含:",
            "   - biosafety: 生物安全防护",
            "   - chemical: 化学试剂安全",
            "   - equipment: 仪器操作安全",
            "8. estimated_duration: 预计总时长，如 '7-8 天'",
            "9. references: 参考文献，每条包含 source 和 url",
            "【思维逻辑 (CoT)】",
            "针对用户给出的疾病靶点（如 SERPINA1 E342K）：",
            "序列设计：计算并给出具体的 gRNA 序列、供体模板或编辑器质粒名称。",
            "细胞准备：从复苏细胞开始计算日期。",
            "转染/递送：明确转染试剂比例、电转参数或病毒滴度。",
            "验证环节：明确取样时间点、DNA提取、Sanger测序或NGS的具体步骤。",
            "【输出示例结构】",
            "Day 1: 细胞接种与准备",
            "09:00：观察 HEK293T 细胞密度，需达到 80%。",
            "09:30：吸除旧培养基，加入 3ml PBS 清洗一次。",
            "10:00：加入 1ml 胰酶消化，在 37°C 孵育 3 分钟。",
            "10:05：加入 2ml 完全培养基终止消化。",
            "10:10：吸取细胞悬液，用血球计数板计数，调整密度至 2×10⁵ cells/ml。",
            "10:20：在 6 孔板中每孔接种 2ml 细胞悬液（共 4×10⁵ cells）。",
            "【重要提示】",
            "- 必须调用可用的 MCP 工具来获取具体信息",
            "- 所有时间、用量、浓度等参数必须明确具体",
            "- 每个步骤的成功标准必须客观可判断",
            "- 使用 file_tools.save_file 保存生成的 protocol 到 agents/phase2_protocol.jsonl",
            "- 输出必须是 JSON 格式，符合 ExperimentalProtocol schema",
            "【开始任务】",
            "当用户输入靶点信息后，立即开始调用子 agents 并执行任务，无需额外确认。",
        ],
        markdown=False,
        share_member_interactions=True,
    )

    