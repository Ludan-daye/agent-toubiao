"""
标书编写智能体 - 核心业务逻辑
"""

import os
from typing import List, Dict, Optional
from enum import Enum
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.messages import HumanMessage, SystemMessage
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
import json
import re
from itertools import islice


class ChapterStatus(str, Enum):
    """章节状态"""
    PENDING = "待编写"
    IN_PROGRESS = "编写中"
    COMPLETED = "已完成"
    REVISED = "已修改"


class Chapter(BaseModel):
    """章节信息"""
    number: str = Field(description="章节编号")
    title: str = Field(description="章节标题")
    description: str = Field(description="章节说明")
    writing_guide: str = Field(description="编写方法")
    required_info: List[str] = Field(default_factory=list, description="需要用户提供的信息")
    writing_examples: List[str] = Field(default_factory=list, description="模板中提供的写作示例或格式指引")
    required_forms: List[str] = Field(default_factory=list, description="需要上传或填报的表格、附件等材料")
    placeholder_fields: List[str] = Field(default_factory=list, description="模板中的具体填空项目，例如带下划线或括号的字段")
    narrative_requirements: List[str] = Field(default_factory=list, description="需要撰写长段落或整体说明的主题")
    requires_content: bool = Field(default=True, description="该章节是否需要填写内容")
    non_fill_reason: Optional[str] = Field(default=None, description="若无需填写的原因说明")
    content: Optional[str] = Field(default=None, description="章节内容")
    status: ChapterStatus = Field(default=ChapterStatus.PENDING, description="章节状态")


class BidStructure(BaseModel):
    """标书结构"""
    chapters: List[Chapter] = Field(description="章节列表")


class BidAgent:
    """标书编写智能体"""

    def __init__(self, api_key: str, base_url: str = None, model: str = "gpt-4"):
        """
        初始化智能体

        Args:
            api_key: OpenAI API密钥
            base_url: API基础URL（可选）
            model: 使用的模型名称
        """
        self.llm = ChatOpenAI(
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=0.7
        )
        self.structure: Optional[BidStructure] = None
        self.current_chapter_index: int = 0

    def analyze_template(self, template_content: str) -> BidStructure:
        """
        分析标书模板内容，提取章节结构

        Args:
            template_content: 模板文件内容

        Returns:
            标书结构对象
        """
        outline = self._extract_outline(template_content)
        outline_snippets = "\n".join(
            f"{idx+1}. 标题候选: {item['raw_heading']}\n"
            f"   内容预览: {item['content_preview']}"
            for idx, item in enumerate(islice(outline, 30))
        )
        if not outline_snippets:
            outline_snippets = "未自动识别到明确的章节标题，请仔细阅读全文。"

        placeholder_snippets = self._extract_placeholder_hints(template_content)
        if not placeholder_snippets:
            placeholder_snippets = "未检测到明显的下划线、括号留白或冒号留空字段。"

        # 构建分析提示词
        parser = PydanticOutputParser(pydantic_object=BidStructure)

        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content="""你是一个专业的标书分析专家。
你的任务是分析投标文件格式模板，提取出所有章节信息，包括：
1. 章节编号和标题
2. 章节的详细说明
3. 该章节的编写方法和注意事项
4. 需要用户提供哪些具体信息才能完成该章节
5. 模板中是否给出了标准写法、段落示例、提示语或必备句式，请逐条记录
6. 模板中出现的下划线/括号留白/冒号后空白等填空项目，请逐项列出，并写明需要填入的字段含义
7. 针对表格或留白较大的区域，判断是否需要撰写较长叙述内容或附上附件，并说明原因
8. 该章节是否附带需要填写/上传的表格、附件、承诺函、盖章页等，请列出名称与用途
9. 如果模板明确指出某部分无需投标人填写，请在结果中标记 `requires_content` 为 False，并提供 `non_fill_reason`

请严格基于原文，不要臆造章节。对于未在模板中出现的章节，不要输出。
如果模板中同一章节包含子条款，请将信息整合于同一章节中。
如模板未提供示例写法或表格，请返回空列表。
请优先参考系统提供的占位符候选，结合上下文进行判断。"""),
            HumanMessage(content=f"""以下是系统自动提取的章节候选，请优先参考：

{outline_snippets}

以下是检测到的可能填空/附件候选，请用于辅助分析：

{placeholder_snippets}

请在全面阅读模板后，输出结构化章节列表。

投标模板全文如下：

{template_content}

{parser.get_format_instructions()}

请为每个章节补充：编写方法、示例写法、填空字段、长段落需求、需提交的附件/表格，以及信息要点。""")
        ])

        messages = prompt.format_messages()
        response = self.llm.invoke(messages)

        # 解析响应
        self.structure = parser.parse(response.content)
        self._post_process_structure()
        return self.structure

    def _extract_outline(self, template_content: str) -> List[Dict[str, str]]:
        """利用正则初步提取章节候选，辅助大模型分析"""
        heading_patterns = [
            r'^第[一二三四五六七八九十百零]{1,4}[章节篇部分]\s*[：:．.\s]*.*$',
            r'^[一二三四五六七八九十百零]{1,3}[、.．]\s*.*$',
            r'^\d+(?:\.\d+)*[\s．.、]*.*$',
            r'^[IVXLCM]+\.\s*.*$',
            r'^[A-Z]{1,2}[.．、]\s*.*$',
        ]
        compiled_patterns = [re.compile(pattern) for pattern in heading_patterns]

        def is_heading_line(line: str) -> bool:
            if any(pattern.match(line) for pattern in compiled_patterns):
                return True
            if len(line) <= 30 and line.endswith(('：', ':')):
                return True
            keywords = ('附件', '目录', '总体说明', '投标书组成', '响应文件', '技术部分', '商务部分')
            if len(line) <= 24 and any(line.startswith(keyword) for keyword in keywords):
                return True
            return False

        sections: List[Dict[str, str]] = []
        current_heading: Optional[str] = None
        current_lines: List[str] = []
        seen_headings = set()

        for line in template_content.splitlines():
            stripped = line.strip()
            if not stripped:
                if current_lines:
                    current_lines.append("")
                continue

            if is_heading_line(stripped):
                if current_heading is not None:
                    sections.append(self._build_section(current_heading, current_lines))
                normalized_heading = stripped.rstrip('：:').strip()
                if normalized_heading in seen_headings and current_lines:
                    # 避免标题重复时丢失内容，将上一段内容并入已有章节
                    sections[-1]['content_preview'] += ' ' + ' '.join(current_lines)
                    current_heading = normalized_heading
                    current_lines = []
                    continue
                seen_headings.add(normalized_heading)
                current_heading = normalized_heading
                current_lines = []
            else:
                if current_heading is not None:
                    current_lines.append(stripped)

        if current_heading is not None:
            sections.append(self._build_section(current_heading, current_lines))

        return sections

    @staticmethod
    def _build_section(heading: str, lines: List[str]) -> Dict[str, str]:
        """清洗章节标题并生成内容预览"""
        content_text = " ".join(line for line in lines if line).strip()
        content_preview = content_text[:200] + ("..." if len(content_text) > 200 else "")
        return {
            "raw_heading": heading,
            "content_preview": content_preview or "（正文为空）",
        }

    @staticmethod
    def _extract_placeholder_hints(template_content: str) -> str:
        """扫描模板，找出可能的填空、附件提示行"""
        hints: List[str] = []
        lines = template_content.splitlines()

        underline_pattern = re.compile(r'(_{3,}|＿{3,}|﹏{3,}|—{3,}|-{5,}|‾{3,})')
        empty_brackets_pattern = re.compile(r'(?:\(|（)\s*(?:\)|）)|【\s*】|［\s*］|\[\s*]|〈\s*〉|<\s*>')
        colon_blank_pattern = re.compile(r'[：:]\s*(?:（\s*）|\(\s*\)|\[?\s*]?|【\s*】|\s{0,3})$')
        attachment_keywords = ('附件', '盖章', '签字', '承诺函', '证明', '资格证书', '复印件')

        for idx, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue

            line_has_placeholder = bool(underline_pattern.search(stripped)) or bool(empty_brackets_pattern.search(stripped))
            line_has_colon_blank = bool(colon_blank_pattern.search(stripped))
            line_has_attachment_hint = any(keyword in stripped for keyword in attachment_keywords)
            line_seems_table = '|' in stripped or '─' in stripped or '┊' in stripped or '\t' in raw_line

            if not any([line_has_placeholder, line_has_colon_blank, line_has_attachment_hint, line_seems_table]):
                continue

            normalized = re.sub(r'\s+', ' ', stripped)
            hints.append(f"{idx}: {normalized}")
            if len(hints) >= 40:
                break

        return "\n".join(hints)

    def _post_process_structure(self) -> None:
        """对分析结果做补充和清洗，确保字段完备"""
        if not self.structure:
            return

        for chapter in self.structure.chapters:
            chapter.required_info = list(dict.fromkeys(chapter.required_info or []))
            chapter.writing_examples = list(dict.fromkeys(chapter.writing_examples or []))
            chapter.required_forms = list(dict.fromkeys(chapter.required_forms or []))
            chapter.placeholder_fields = list(dict.fromkeys(chapter.placeholder_fields or []))
            chapter.narrative_requirements = list(dict.fromkeys(chapter.narrative_requirements or []))
            if chapter.requires_content is None:
                chapter.requires_content = True
            if not chapter.requires_content and not chapter.non_fill_reason:
                chapter.non_fill_reason = "模板说明该部分无需填写。"

            if chapter.required_forms:
                attachment_hint = f"准备并上传：{'、'.join(chapter.required_forms)}"
                if not any('附件' in info or '上传' in info for info in chapter.required_info):
                    if attachment_hint not in chapter.required_info:
                        chapter.required_info.append(attachment_hint)

    def get_structure_dict(self) -> Dict:
        """获取结构的字典表示"""
        if not self.structure:
            return {"chapters": []}
        return self.structure.model_dump()

    def add_chapter(self, chapter_data: Dict) -> None:
        """
        添加新章节

        Args:
            chapter_data: 章节数据字典
        """
        if not self.structure:
            self.structure = BidStructure(chapters=[])

        chapter = Chapter(**chapter_data)
        self.structure.chapters.append(chapter)

    def update_chapter(self, index: int, **kwargs) -> None:
        """
        更新章节信息

        Args:
            index: 章节索引
            **kwargs: 要更新的字段
        """
        if not self.structure or index >= len(self.structure.chapters):
            raise ValueError("无效的章节索引")

        chapter = self.structure.chapters[index]
        for key, value in kwargs.items():
            if hasattr(chapter, key):
                setattr(chapter, key, value)

    def get_chapter(self, index: int) -> Optional[Dict]:
        """获取指定章节"""
        if not self.structure or index >= len(self.structure.chapters):
            return None
        return self.structure.chapters[index].model_dump()

    def write_chapter(self, chapter_index: int, user_input: str) -> str:
        """
        根据用户输入编写章节内容

        Args:
            chapter_index: 章节索引
            user_input: 用户提供的信息

        Returns:
            生成的章节内容
        """
        if not self.structure or chapter_index >= len(self.structure.chapters):
            raise ValueError("无效的章节索引")

        chapter = self.structure.chapters[chapter_index]

        # 更新章节状态
        chapter.status = ChapterStatus.IN_PROGRESS

        if not chapter.requires_content:
            note = chapter.non_fill_reason or "模板说明该部分无需由投标人填写。"
            chapter.content = note
            chapter.status = ChapterStatus.COMPLETED
            return note

        examples_section = "\n".join(f"- {item}" for item in chapter.writing_examples) if chapter.writing_examples else "（模板未提供示例写法，可根据招标文件自行发挥。）"
        forms_section = "\n".join(f"- {item}" for item in chapter.required_forms) if chapter.required_forms else "（本章节未单独列出需要上传的表格或附件，仍请结合模板确认。）"
        placeholder_section = "\n".join(f"- {item}" for item in chapter.placeholder_fields) if chapter.placeholder_fields else "（模板未标注明确的填空字段。）"
        narrative_section = "\n".join(f"- {item}" for item in chapter.narrative_requirements) if chapter.narrative_requirements else "（模板未特别指出需要扩写的长段说明。）"
        info_section = "\n".join(f"- {item}" for item in chapter.required_info) if chapter.required_info else "（模板未明确列出需要提供的信息，请结合上下文补充。）"

        placeholder_prompt_tail = ""
        if chapter.placeholder_fields:
            placeholder_prompt_tail = "请确保生成内容能够自然覆盖以上所有填空字段，可按原顺序在正文或列表中逐条呈现。"

        narrative_prompt_tail = ""
        if chapter.narrative_requirements:
            narrative_prompt_tail = "针对需要撰写的长段说明，请采用分段或小标题的方式详细阐述，避免简单罗列。"

        forms_prompt_tail = ""
        if chapter.required_forms:
            forms_prompt_tail = "请在章节末尾用“【请准备并上传：...】”形式再次提醒用户按模板要求提交上述表格或附件。"

        instructions_tail = "\n".join(filter(None, [
            placeholder_prompt_tail,
            narrative_prompt_tail,
            forms_prompt_tail
        ]))

        # 构建编写提示词
        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content=f"""你是一个专业的标书编写专家。
你正在编写投标文件的"{chapter.title}"章节。

章节要求：
{chapter.description}

编写指南：
{chapter.writing_guide}

模板示例 / 固定写法参考：
{examples_section}

模板填空字段：
{placeholder_section}

需撰写的重点说明：
{narrative_section}

本章节需提交或引用的表格/附件：
{forms_section}

关键信息要点（务必覆盖）：
{info_section}

请根据用户提供的信息，编写专业、规范的投标文件内容。
内容应该：
1. 符合招标文件的格式要求
2. 语言专业、准确
3. 逻辑清晰、条理分明
4. 包含必要的承诺和保证
5. 符合相关法律法规要求
{instructions_tail if instructions_tail else ''}
"""),
            HumanMessage(content=f"""用户提供的信息：

{user_input}

请根据以上信息编写本章节内容。""")
        ])

        messages = prompt.format_messages()
        response = self.llm.invoke(messages)

        # 保存内容
        chapter.content = response.content
        chapter.status = ChapterStatus.COMPLETED

        return response.content

    def revise_chapter(self, chapter_index: int, revision_request: str) -> str:
        """
        修改章节内容

        Args:
            chapter_index: 章节索引
            revision_request: 修改要求

        Returns:
            修改后的内容
        """
        if not self.structure or chapter_index >= len(self.structure.chapters):
            raise ValueError("无效的章节索引")

        chapter = self.structure.chapters[chapter_index]

        if not chapter.content:
            raise ValueError("章节还未编写")

        # 构建修改提示词
        prompt = ChatPromptTemplate.from_messages([
            SystemMessage(content=f"""你是一个专业的标书编写专家。
你需要根据用户的修改意见，修改投标文件的"{chapter.title}"章节。

原始内容：
{chapter.content}

请根据用户的修改要求，对内容进行调整和优化。"""),
            HumanMessage(content=f"""修改要求：

{revision_request}

请提供修改后的完整内容。""")
        ])

        messages = prompt.format_messages()
        response = self.llm.invoke(messages)

        # 更新内容
        chapter.content = response.content
        chapter.status = ChapterStatus.REVISED

        return response.content

    def export_to_word(self, output_path: str) -> None:
        """
        导出为Word文档

        Args:
            output_path: 输出文件路径
        """
        if not self.structure:
            raise ValueError("没有可导出的内容")

        doc = Document()

        # 设置标题
        title = doc.add_heading('投标文件', 0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # 添加各章节内容
        for chapter in self.structure.chapters:
            # 章节标题
            heading = doc.add_heading(f"{chapter.number}. {chapter.title}", level=1)

            # 章节内容
            if chapter.content:
                paragraphs = chapter.content.split('\n')
                for para_text in paragraphs:
                    if para_text.strip():
                        para = doc.add_paragraph(para_text)
                        para.paragraph_format.line_spacing = 1.5
            else:
                doc.add_paragraph("【待补充】")

            # 添加分页符（除了最后一章）
            if chapter != self.structure.chapters[-1]:
                doc.add_page_break()

        # 保存文档
        doc.save(output_path)

    def save_progress(self, filepath: str) -> None:
        """保存当前进度"""
        if not self.structure:
            return

        data = {
            "current_chapter_index": self.current_chapter_index,
            "structure": self.structure.model_dump()
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load_progress(self, filepath: str) -> None:
        """加载之前的进度"""
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self.current_chapter_index = data["current_chapter_index"]
        self.structure = BidStructure(**data["structure"])

    def reset(self) -> None:
        """重置状态"""
        self.structure = None
        self.current_chapter_index = 0
