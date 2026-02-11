import os
from pathlib import Path
from agno.agent import Agent
from agno.db.sqlite import AsyncSqliteDb
from agno.models.cerebras import Cerebras
from agno.models.openrouter import OpenRouter
from agno.models.openai.like import OpenAILike
from agno.team import Team
from dotenv import load_dotenv
from agents.geno_toolkit import GenoToolkitLite
from agents.schemas import AgentOutput, FinalOutput
from agno.skills import Skills, LocalSkills
from agno.tools.mcp import MCPTools, StreamableHTTPClientParams
from agno.tools.file import FileTools
from mcp import StdioServerParameters

load_dotenv()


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

def _build_web_agent(task_dir: Path) -> Agent:
    return Agent(
        name="WebAgent",
        role="Web Researcher",
        model=_get_model(),
        tools=[GenoToolkitLite(task_dir=task_dir), jina_tools, FileTools(base_dir=task_dir)],
        output_schema=AgentOutput,
        instructions=[
            "你负责全网检索(指南/患者组织/监管机构/企业官网/新闻/药物现状)。",
            "优先使用 Jina 的 search_query + read_url 获取页面内容，聚焦问题本身。",
            "输出必须符合 AgentOutput schema，并包含 evidence_prefix 与 evidence_id。",
            "evidence_id 规则: {evidence_prefix}-{NN}，NN 从 01 开始递增。",
            "evidence 至少 3 条，snippet 必须是页面核心结论的完整摘录。",
            "如果证据不足，answer 输出“不确定”，并在 evidence 里说明缺口。",
            "完成后用 file_tools.save_file 保存到 agents/<task_id>.jsonl，file_name 必须是相对 task_dir 的路径，contents 必须是严格 JSON 字符串。",
        ],
        skills=Skills(loaders=[LocalSkills("search-skills")]),
        markdown=False,
    )


def _build_paper_agent(task_dir: Path, name: str) -> Agent:
    return Agent(
        name=name,
        role="Literature Researcher",
        model=_get_model(),
        tools=[GenoToolkitLite(task_dir=task_dir), FileTools(base_dir=task_dir)],
        output_schema=AgentOutput,
        instructions=[
            "你负责文献检索(EuropePMC)，优先系统综述与临床试验。",
            "使用 paper_search_tool 获取文献列表，必要时改写 query 以提高相关性。",
            "如果这篇文章值得研究，调用 ingest_tool 获取全文内容。",
            "ingest_tool 返回后，优先读取 processed/<doc_id>/full.md。",
            "输出必须包含 evidence_prefix 与 evidence_id。",
            "evidence_id 规则: {evidence_prefix}-{NN}，NN 从 01 开始递增。",
            "evidence 至少 3 条，snippet 必须来自摘要或全文结论。",
            "如果证据不足，answer 输出“不确定”，并在 evidence 里说明缺口。",
            "完成后用 file_tools.save_file 保存到 agents/<task_id>.jsonl，file_name 必须是相对 task_dir 的路径，contents 必须是严格 JSON 字符串。",
        ],
        markdown=False,
    )

def _build_genedb_agent(task_dir: Path) -> Agent:
    return Agent(
        name="GeneDBAgent",
        role="Genetic Database Analyst",
        model=_get_model(),
        tools=[jina_tools, biomni_tools, FileTools(base_dir=task_dir)],
        output_schema=AgentOutput,
        instructions=[
            "你负责基因数据库检索(如 NCBI Gene/ClinVar/Orphanet/GeneReviews 等)。",
            "优先使用可用的 skills；不足时再用 Jina search_query + read_url。",
            "输出必须符合 AgentOutput schema，并包含 evidence_prefix 与 evidence_id。",
            "evidence_id 规则: {evidence_prefix}-{NN}，NN 从 01 开始递增。",
            "evidence 至少 3 条，snippet 必须是权威来源的短摘录。",
            "如果证据不足，answer 输出“不确定”，并在 evidence 里说明缺口。",
            "完成后用 file_tools.save_file 保存到 agents/<task_id>.jsonl，file_name 必须是相对 task_dir 的路径，contents 必须是严格 JSON 字符串。",
        ],
        markdown=False,
    )


def get_ranking_team(task_dir: Path) -> Team:
    web_agent = _build_web_agent(task_dir)
    paper_agent_1 = _build_paper_agent(task_dir, name="PaperAgent1")
    paper_agent_2 = _build_paper_agent(task_dir, name="PaperAgent2")
    genedb_agent = _build_genedb_agent(task_dir)
    return Team(
        members=[web_agent, paper_agent_1, paper_agent_2, genedb_agent],
        db=AsyncSqliteDb(db_file="my_os.db"),
        name="Phase1Team",
        role="Phase 1 Orchestrator",
        model=_get_model(),
        tools=[jina_tools,FileTools(base_dir=task_dir)],
        description="一个面向遗传病的循证 DeepResearch 团队：通过检索全网/文献/基因库，产出可追溯证据链与三维评分（严重性/紧迫性/可行性）",
        output_schema=FinalOutput,
        instructions=[
            "你是 Phase1 的协调者(Team Leader)，负责制定检索计划、并发调度成员并最终输出评分。",
            "请同时委派多个成员进行工作，以获得并发执行效果，避免长解释。",
            "你可以多次调用同一成员；每次调用必须分配唯一 task_id。",
            "请先生成 plan 对象(disease + subtasks + evidence_prefix)，并用 file_tools.save_file 保存到 plan.json。",
            "下发子任务时必须包含 evidence_prefix，确保子agent生成对应 evidence_id。",
            "最终你需要整合所有证据，生成 evidence_index(不重写 evidence_id) 与最终评分 JSON。",
            "最终输出必须按“事实层/评价层/证据层”组织：",
            "事实层: disease_id/synonyms/genes/variants/epidemiology/treatments/targets；",
            "评价层: scores(severity/urgency/feasibility/overall)；",
            "证据层: evidence_index。",
            "稳定标识必须优先提供：disease_id 使用 MONDO/OMIM/Orphanet；genes 使用 HGNC symbol/hgnc_id；variants 使用 HGVS/rsid/ClinVar。",
            "事实层每个字段尽量附 evidence_id 列表；如缺失证据，保留字段为空，并在 data_quality.coverage 标注低覆盖。",
            "评分维度与判据（单项满分10分）:",
            "1) severity: 疾病负担/死亡率/不可逆损伤/生活质量影响",
            "2) urgency: 治疗空白/进展速度/窗口期/延误即恶化因素",
            "3) feasibility: 靶点明确/是否单基因/治疗路径(AAV/siRNA/ASO/蛋白替代/小分子)/递送可行性/临床或动物模型",
            "scores.overall 需给出加权公式(calc)，默认权重 severity 0.4 / urgency 0.3 / feasibility 0.3，并给出 overall.confidence(0-1)。",
            "请从检索结果中提取关键的致病基因与变异点位信息(如 SNP ID, 氨基酸变更, 常用别名)，填入 targets 字段。",
            "输出必须是最终 JSON 结构(含 evidence_index)。不要输出多余解释。",
            "在输出前，使用 file_tools.save_file 保存 output/evidence_index.json 与 output/final.json，file_name 必须是相对 task_dir 的路径，contents 必须是严格 JSON 字符串。",
        ],
        markdown=False,
        share_member_interactions=True,
    )
