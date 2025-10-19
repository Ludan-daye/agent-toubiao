#!/bin/bash

echo "========================================="
echo "标书编写智能体 - 多用户版"
echo "========================================="
echo ""

# 进入项目目录
cd "$(dirname "$0")"

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo "❌ 虚拟环境不存在，请先创建虚拟环境"
    echo "运行: python3 -m venv venv"
    exit 1
fi

# 激活虚拟环境
echo "📦 激活虚拟环境..."
source venv/bin/activate

# 检查依赖
echo "📋 检查依赖..."
pip install -q flask-sqlalchemy flask-login flask-cors 2>/dev/null

# 启动应用
echo ""
echo "🚀 启动应用..."
echo ""
echo "访问地址: http://127.0.0.1:5001"
echo "默认管理员: admin / admin123"
echo ""
echo "按 Ctrl+C 停止服务"
echo "========================================="
echo ""

python app_multi_user.py
