"""
真实模型演示脚本：调用 BidAgent.analyze_template / write_chapter，验证新版字段识别与写作提示。

运行方式：
    ./venv/bin/python tests/demo_real_template_analysis.py

前置条件：
    - 已在环境变量或 .env 中配置可用的 OPENAI_API_KEY / OPENAI_API_BASE / MODEL
    - 若未配置，将自动提示并退出，不会抛出异常。
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from textwrap import dedent

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from bid_agent import BidAgent
from app_multi_user import app as flask_app, SystemConfig


def load_config_from_db() -> dict[str, str | None]:
    """读取系统配置表中的 API 信息."""
    config = {
        "api_key": None,
        "base_url": None,
        "model": None,
    }

    with flask_app.app_context():
        rows = SystemConfig.query.filter(SystemConfig.key.in_(["api_key", "api_base_url", "model"])).all()
        for row in rows:
            if row.key == "api_key":
                config["api_key"] = row.value
            elif row.key == "api_base_url":
                config["base_url"] = row.value
            elif row.key == "model":
                config["model"] = row.value

    return config


def build_sample_template() -> str:
    return dedent(
        """
        第一章 项目概况
        项目名称：____________________
        项目地点：（              ）
        总投资金额：___________ 万元
        建设周期：____个月
        请详细阐述项目背景和立项依据，同时说明周边环境及区位优势。
        附件A：项目基本情况表（需填写后上传）

        第二章 施工组织与进度计划
        请结合招标文件要求，提供施工组织机构设置、主要人员安排、质量安全措施等。
        （此部分需撰写详细说明，可包含若干小节）

        第三章 投标文件签署页
        法定代表人（签字）：___________
        公司盖章处：___________
        招标文件已提供完整格式，本页只需打印、签字并盖章，随后上传扫描件。
        附件B：投标函签字盖章页
        """
    ).strip()


def main() -> None:
    config = load_config_from_db()

    api_key = config.get("api_key") or os.getenv("OPENAI_API_KEY")
    base_url = config.get("base_url") or os.getenv("OPENAI_API_BASE")
    model = config.get("model") or os.getenv("MODEL") or "gpt-4o-mini"

    if not api_key or "你的" in api_key:
        print("⚠️ 未检测到有效的 API 配置，请在管理员后台保存或设置环境变量后再运行。")
        return

    print(f"使用模型: {model} (base_url={base_url or '默认'})")

    agent = BidAgent(api_key=api_key, base_url=base_url, model=model)

    template = build_sample_template()
    print("\n🧭 调用 analyze_template()，请稍候...")
    structure = agent.analyze_template(template)

    for idx, chapter in enumerate(structure.chapters, start=1):
        print(f"\n=== 章节 {idx}: {chapter.title} ===")
        print("需要填写:", "是" if chapter.requires_content else "否")
        if chapter.non_fill_reason:
            print("无需填写原因:", chapter.non_fill_reason)
        print("填空字段:", chapter.placeholder_fields or "无")
        print("长段说明:", chapter.narrative_requirements or "无")
        print("附件/表格:", chapter.required_forms or "无")
        print("必备信息:", chapter.required_info or "无")

    # 选取首个需要填写的章节，演示写作流程
    target_index = None
    for idx, chapter in enumerate(structure.chapters):
        if chapter.requires_content:
            target_index = idx
            break

    if target_index is None:
        print("\n未找到需要编写的章节，结束。")
        return

    chapter = structure.chapters[target_index]
    print(f"\n📝 调用 write_chapter() -> {chapter.title}")
    user_input = dedent(
        """
        项目名称：鸿雁智慧园区建设项目
        项目地点：杭州市拱墅区智慧谷
        总投资金额：3.6 亿元
        建设周期：24 个月
        项目背景：响应数字经济发展战略，打造区域智慧产业集聚平台。
        区位环境：毗邻地铁口，周边配套齐全，适宜创新企业入驻。
        """
    ).strip()

    content = agent.write_chapter(target_index, user_input)
    print("\n=== AI 生成内容（截断展示 600 字）===")
    print(content[:600] + ("..." if len(content) > 600 else ""))


if __name__ == "__main__":
    main()
