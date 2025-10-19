# DeepSeek API 使用说明

## 🚀 配置DeepSeek API

### 方法1: 在Web界面配置（推荐）

1. 启动应用并访问 http://127.0.0.1:5001

2. 在步骤1配置页面填写：
   - **API密钥**: 你的DeepSeek API Key（从 https://platform.deepseek.com 获取）
   - **API基础URL**: `https://api.deepseek.com/v1`
   - **模型**: 选择 `DeepSeek Chat`

3. 点击"下一步"开始使用

### 方法2: 通过环境变量配置

编辑 `.env` 文件：

```env
# DeepSeek API 配置
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxx  # 你的DeepSeek API密钥
OPENAI_API_BASE=https://api.deepseek.com/v1
MODEL=deepseek-chat

# Flask配置
SECRET_KEY=your-secret-key-change-in-production
```

然后重启应用。

## 📝 获取DeepSeek API密钥

1. 访问 https://platform.deepseek.com
2. 注册/登录账号
3. 进入API管理页面
4. 创建新的API密钥
5. 复制密钥（格式类似：sk-xxxxxxxxxxxxxxxx）

## 💰 价格优势

DeepSeek API比OpenAI便宜很多：
- **DeepSeek Chat**: ¥1/百万tokens（输入）
- **GPT-4**: $30/百万tokens

性价比极高，适合标书编写这种需要大量文本生成的场景。

## ✅ 使用示例

### Web界面配置示例

```
API密钥: sk-1234567890abcdefghijklmnopqrstuvwxyz
API基础URL: https://api.deepseek.com/v1
模型: DeepSeek Chat
```

### 代码配置示例

```python
from bid_agent import BidAgent

agent = BidAgent(
    api_key="sk-1234567890abcdefghijklmnopqrstuvwxyz",
    base_url="https://api.deepseek.com/v1",
    model="deepseek-chat"
)
```

## 🔧 模型对比

| 模型 | 提供商 | 价格 | 适用场景 |
|------|--------|------|----------|
| deepseek-chat | DeepSeek | ¥1/M tokens | 标书编写（推荐） |
| gpt-4 | OpenAI | $30/M tokens | 高质量要求 |
| gpt-3.5-turbo | OpenAI | $0.5/M tokens | 快速测试 |

## 📌 注意事项

1. **API密钥安全**: 不要将API密钥提交到Git仓库
2. **网络连接**: 确保能访问 api.deepseek.com
3. **余额充值**: 使用前确保DeepSeek账户有余额
4. **速率限制**: 注意API调用频率限制

## 🎯 完整启动流程

```bash
# 1. 进入项目目录
cd "/Users/a1-6/iCloud云盘（归档）/Desktop/文稿 - 杰的MacBook Pro/公司/ai-agent"

# 2. 激活虚拟环境
source venv/bin/activate

# 3. 启动应用
python app_multi_user.py

# 4. 浏览器访问
# http://127.0.0.1:5001
```

## 🔍 测试API连接

可以先用curl测试DeepSeek API是否正常：

```bash
curl https://api.deepseek.com/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "deepseek-chat",
    "messages": [{"role": "user", "content": "你好"}]
  }'
```

如果返回正常响应，说明API可用。

## 💡 使用建议

1. **首次使用**: 建议先用小额充值测试
2. **批量使用**: DeepSeek性价比高，适合批量处理标书
3. **质量要求**: 对于重要标书，可以先用DeepSeek生成，再用GPT-4优化
4. **成本控制**: 一份标书大约消耗10-50万tokens，成本约¥0.1-0.5元

## 🆘 常见问题

### Q1: API密钥无效？
A: 检查是否正确复制，确保以 `sk-` 开头

### Q2: 连接超时？
A: 检查网络，确保能访问 api.deepseek.com

### Q3: 余额不足？
A: 登录DeepSeek平台充值

### Q4: 响应速度慢？
A: DeepSeek速度一般比GPT-3.5慢，但比GPT-4快

---

**推荐配置**: DeepSeek Chat + ¥10充值 = 可生成约20份标书 🎉
