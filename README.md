# 标书编写智能体（AI Bid Writer）

基于 **Flask + LangChain + OpenAI 接口** 的标书智能编写系统，提供角色划分、模板管理与审计追踪等能力，帮助团队协同完成高质量投标文件。系统能够自动解析标书模板、提取章节结构、引导信息采集，并生成符合投标规范的 Word 文档。

---

## 核心能力
- **模板解析**：上传 `.doc/.docx/.txt` 模板，自动识别章节编号、说明、编写要求以及需要收集的资料。
- **交互式写作流程**：逐章节展示提示、收集关键信息、调用大模型生成规范文本，并支持修改重写。
- **实时进度与预览**：通过进度条与内容预览掌握编写状态，随时确认或回退。
- **Word 导出**：自动排版生成完整投标文件，可直接下载审阅或提交。
- **多用户管理（可选）**：内置管理员后台，可管理用户账号、配置 API、维护模板库存、追踪标书历史。

---

## 目录结构概览
```
ai-agent/
├── app_multi_user.py      # 多用户 Flask 应用（含管理后台）
├── bid_agent.py           # LangChain 调度与 Word 导出逻辑
├── models.py              # SQLAlchemy 模型及关系定义
├── templates/             # 前端模板（登录/控制台/标书编辑器等）
├── static/                # 前端脚本与样式（管理员/用户端）
├── uploads/               # 模板上传目录
├── outputs/               # 文档导出目录
├── instance/              # 默认 SQLite 实例文件存放位置
├── requirements.txt       # Pip 依赖清单
├── README.md              # 项目说明（当前文档）
└── 启动说明.md/多用户系统说明.md 等辅助文档
```

---

## 依赖环境
- Python 3.9+
- macOS 自带 `textutil` 用于 Word → TXT 转换；其他平台可改用 `pandoc`
- 可访问的 OpenAI 兼容接口（OpenAI、Azure OpenAI、DeepSeek、其他第三方兼容服务均可）

### 安装步骤
```bash
# 进入项目
cd /path/to/ai-agent

# 创建并激活虚拟环境（推荐）
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

---

## 配置说明
### 1. 环境变量（可选但推荐）
复制 `.env.example` 并按需修改：
```bash
cp .env.example .env
```
关键项：
```env
OPENAI_API_KEY=sk-************
OPENAI_API_BASE=https://api.openai.com/v1   # 使用第三方服务时按需修改
MODEL=gpt-4                                 # 默认模型，可写兼容模型名
SECRET_KEY=your-secret-key                  # Flask 会话密钥
```

### 2. 运行时配置
- 管理员登录后台 → “系统配置” 页填写 API Key / Base URL / 模型。

---

## 快速启动
### 运行多用户协同版
```bash
source venv/bin/activate
python app_multi_user.py
```
- 默认后台账号：`admin / admin123`  
- 首页根据角色跳转至管理员或普通用户控制台  
- 后台可创建新用户、上传模板、配置 API、查看标书历史

---

## 核心流程详解
1. **模板分析**  
   - 支持 `.doc` / `.docx` / `.txt`  
   - 自动转换成文本并调用 LangChain 提取章节结构
2. **结构确认与自定义**  
   - 系统列出章节编号、说明、编写方法、必填信息  
   - 支持增删改章节，确保模板与招标要求匹配
3. **交互式写作**  
   - 针对每个章节列出所需材料  
   - 用户输入事实信息后，AI 生成完整内容  
   - 可重复修改直至满意
4. **导出审阅**  
   - `python-docx` 生成排版良好的 Word  
   - 多用户模式会记录导出时间与操作历史

---

## 多用户特性
- **角色权限**  
  - 管理员：用户管理、系统配置、模板库维护、数据统计  
  - 普通用户：创建/编辑/删除标书、确认结构、编写章节、导出文档
- **数据分层**  
  - `bid_system.db`：用户、系统配置、模板  
  - `bids.db`：标书主体及变更历史  
  - 应用启动时自动检查并补齐旧表缺失字段，保证向后兼容
- **标书历史记录**  
  - 记录创建、写作、修改、导出等操作，便于审计回溯

---

## 技术要点
- **后端**：Flask、Flask-Login、Flask-SQLAlchemy、Pydantic、LangChain、python-docx
- **前端**：原生 HTML/CSS/JS，Fetch API 与轻量交互逻辑
- **AI 调用**：`langchain-openai` 封装；可对接多种兼容 OpenAI 格式的模型
- **持久化**：SQLite（默认），结构字段使用 `MutableDict`，自动追踪 JSON 更新
- **文档转换**：macOS `textutil`；其他平台可替换为 `pandoc` 或自定义转换脚本

---

## 常见问题
| 问题 | 说明 |
| ---- | ---- |
| 上传 Word 失败 | 确认系统安装 `textutil`（macOS）或自行安装 `pandoc` 及在代码中修改转换命令。 |
| AI 调用报错 | 检查 API Key、Base URL、模型名称是否正确；确认网络可达、余额充足。 |
| 章节内容未保存 | 多用户模式已启用 `MutableDict` 自动跟踪；若使用旧数据库，重启应用保证自动迁移生效。 |
| 无法导出 Word | 检查 `outputs/` 目录写权限；确保章节内容已生成；错误信息会在服务端日志中给出。 |
| 想切换其他模型 | 在配置中填入新的 `OPENAI_API_BASE` 与 `MODEL` 即可。支持任意遵循 OpenAI ChatCompletion 协议的服务。 |

---

## 开发与扩展建议
- 如需批量生成，可直接调用 REST API（详见 `app_multi_user.py` 中 `/api/*` 路由）。
- 可自行替换 LangChain Prompt、配置温度等参数以调整文风。
- 若部署到生产环境，推荐使用 Gunicorn + Nginx，并将 SQLite 替换为 MySQL/PostgreSQL。
- 标书模板与实际内容涉及敏感信息，部署时请关注访问控制与日志清理。
- 测试或调试时请直接使用现有数据库文件，系统不会自动还原数据；如需回滚请提前自行备份。

---

## 许可与支持
本项目定位为企业内部使用。若需定制开发或技术支持，请联系原开发团队或根据实际需求自行扩展。

---

> 祝您借助 AI 高效完成投标工作！如遇问题，可结合 `启动说明.md`、`多用户系统说明.md` 等文档获取更多帮助。***
