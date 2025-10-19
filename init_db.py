#!/usr/bin/env python
"""
初始化数据库脚本
"""
from app_multi_user import app, db
from models import User, SystemConfig, BidTemplate, Bid, BidHistory

def init_database():
    with app.app_context():
        # 创建所有表
        db.create_all()
        print("✅ 数据库表创建成功")

        # 检查是否存在管理员用户
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            # 创建默认管理员
            admin = User(
                username='admin',
                email='admin@example.com',
                role='admin'
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("✅ 默认管理员创建成功: admin / admin123")
        else:
            print("ℹ️  管理员已存在")

        # 检查系统配置
        api_key = SystemConfig.query.filter_by(key='api_key').first()
        if not api_key:
            print("⚠️  请在管理后台配置 DeepSeek API 密钥")
        else:
            print("✅ API 配置已存在")

        print("\n数据库初始化完成！")

if __name__ == '__main__':
    init_database()
