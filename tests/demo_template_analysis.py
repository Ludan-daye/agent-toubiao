"""
演示脚本：展示新版 BidAgent 对模板占位符 / 附件提示等字段的处理流程。

运行方式：
    ./venv/bin/python tests/demo_template_analysis.py

脚本会：
1. 伪造一个包含下划线、括号、冒号留白以及附件提示的模板文本；
2. 使用 StubLLM 替换真实大模型，返回带有新字段的结构化响应；
3. 调用 BidAgent.analyze_template，并打印占位符识别与章节要点；
4. 演示 normalize_structure_dict 对旧结构的兼容补齐效果。
"""

from __future__ import annotations

import json
from textwrap import dedent
from types import SimpleNamespace

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from bid_agent import BidAgent, ChapterStatus
from app_multi_user import normalize_structure_dict


class StubLLM:
    """模拟 ChatOpenAI，返回预构造的结构化章节."""

    def __init__(self, response_payload: dict):
        self._payload = response_payload

    def invoke(self, messages):
        # BidAgent 使用 response.content 读取模型输出
        return SimpleNamespace(content=json.dumps(self._payload, ensure_ascii=False, indent=2))


def build_stub_response() -> dict:
    """构造包含占位符、长段说明、附件等字段的响应."""
    return {
        "chapters": [
            {
                "number": "1",
                "title": "项目概况",
                "description": "介绍项目基本信息、地理位置、建设规模等。",
                "writing_guide": "围绕项目背景、目标、投资情况展开，注意与模板示例保持语气一致。",
                "required_info": ["项目名称", "项目地点", "总投资金额", "建设周期"],
                "writing_examples": [
                    "本项目位于……，总投资约……，建设周期预计……。",
                ],
                "required_forms": ["附件A：项目基本情况表"],
                "placeholder_fields": ["项目名称", "项目地点", "总投资", "建设周期"],
                "narrative_requirements": ["项目背景与立项依据", "周边环境及区位分析"],
                "requires_content": True,
                "non_fill_reason": None,
                "status": ChapterStatus.PENDING.value,
            },
            {
                "number": "2",
                "title": "投标文件签署页",
                "description": "按模板原样打印并加盖公章，招标文件已提供完整文本。",
                "writing_guide": "无需编写正文，直接留空；线下盖章后上传扫描件。",
                "required_info": [],
                "writing_examples": [],
                "required_forms": ["附件B：投标函签字盖章页"],
                "placeholder_fields": ["法定代表人签字", "公司盖章"],
                "narrative_requirements": [],
                "requires_content": False,
                "non_fill_reason": "模板已提供固定格式，仅需打印并盖章，无需 AI 编写内容。",
                "status": ChapterStatus.PENDING.value,
            },
        ]
    }


def main():
    template_text = dedent(
        """
        第一章 项目概况
        项目名称：____________________
        项目地点：（              ）
        总投资金额：___________ 万元
        建设周期：____个月
        请详细阐述项目背景和立项依据，同时说明周边环境及区位优势。
        附件A：项目基本情况表（需填写后上传）

        第二章 投标文件签署页
        法定代表人（签字）：___________
        公司盖章处：___________
        招标文件已提供完整格式，本页只需打印、签字并盖章，随后上传扫描件。
        附件B：投标函签字盖章页
        """
    ).strip()

    stub_response = build_stub_response()
    agent = BidAgent(api_key="stub-key")
    agent.llm = StubLLM(stub_response)

    print("🧭 占位符候选（由 _extract_placeholder_hints 自动识别）:")
    print(agent._extract_placeholder_hints(template_text))
    print("\n🔍 调用 analyze_template ...")
    structure = agent.analyze_template(template_text)

    for idx, chapter in enumerate(structure.chapters, start=1):
        print(f"\n=== 章节 {idx}: {chapter.title} ===")
        print("需要填写内容:", "是" if chapter.requires_content else "否")
        if chapter.non_fill_reason:
            print("无需填写原因:", chapter.non_fill_reason)
        print("填空字段:", chapter.placeholder_fields or "无")
        print("长段说明:", chapter.narrative_requirements or "无")
        print("附件/表格:", chapter.required_forms or "无")
        print("必备信息:", chapter.required_info or "无")

    print("\n🧪 normalize_structure_dict 兼容性演示:")
    raw_structure = {
        "chapters": [
            {
                "title": "旧格式章",
                "method": "旧的写作方法字段",
                "requirements": ["联系人", "联系电话"],
                "required_forms": "附件C：安全承诺书",
                "requires_content": "false",
            }
        ]
    }
    normalized = normalize_structure_dict(raw_structure)
    print(json.dumps(normalized, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
