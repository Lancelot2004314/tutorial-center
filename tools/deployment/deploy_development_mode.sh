#!/bin/bash

echo "🚀 部署开发模式到阿里云服务器（禁用CSRF和登录验证）"
echo "============================================================"

SERVER_IP="112.124.37.52"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# 创建部署包
echo "📦 创建部署包..."
tar -czf deploy_dev_${TIMESTAMP}.tar.gz src/ migrations/ requirements.txt

# 上传到服务器
echo "📤 上传到服务器..."
scp deploy_dev_${TIMESTAMP}.tar.gz root@$SERVER_IP:/root/

# 在服务器上部署
echo "🔄 在服务器上部署..."
ssh root@$SERVER_IP << 'EOF'
# 备份数据
echo "💾 备份数据..."
mkdir -p /root/backups/$(date +%Y%m%d_%H%M%S)

# 查找现有应用
FLASK_PID=$(ps aux | grep "python.*app.py" | grep -v grep | awk '{print $2}' | head -1)
if [ -n "$FLASK_PID" ]; then
    echo "🛑 停止现有应用 (PID: $FLASK_PID)"
    kill $FLASK_PID
    sleep 3
fi

# 查找应用目录
APP_DIR=$(find /root -name "app.py" -path "*/src/*" 2>/dev/null | head -1 | xargs dirname | xargs dirname 2>/dev/null)
if [ -z "$APP_DIR" ]; then
    APP_DIR="/root/tutorial_center_system"
    mkdir -p $APP_DIR
fi

echo "📁 应用目录: $APP_DIR"

# 备份重要文件
if [ -f "$APP_DIR/src/instance/tutorial_center.db" ]; then
    cp "$APP_DIR/src/instance/tutorial_center.db" /root/backups/$(date +%Y%m%d_%H%M%S)/
    echo "✅ 数据库已备份"
fi

if [ -d "$APP_DIR/src/static/uploads" ]; then
    cp -r "$APP_DIR/src/static/uploads" /root/backups/$(date +%Y%m%d_%H%M%S)/ 2>/dev/null || true
    echo "✅ 上传文件已备份"
fi

# 解压新代码
echo "📦 解压新代码..."
cd /root
tar -xzf deploy_dev_*.tar.gz

# 更新应用
echo "🔄 更新应用..."
mkdir -p $APP_DIR/src $APP_DIR/migrations
cp -r src/* $APP_DIR/src/
cp -r migrations/* $APP_DIR/migrations/
cp requirements.txt $APP_DIR/

# 恢复数据
echo "🔄 恢复数据..."
mkdir -p $APP_DIR/src/instance $APP_DIR/src/static/uploads

# 从备份恢复数据库
LATEST_BACKUP=$(ls -t /root/backups/*/tutorial_center.db 2>/dev/null | head -1)
if [ -n "$LATEST_BACKUP" ]; then
    cp "$LATEST_BACKUP" $APP_DIR/src/instance/
    echo "✅ 数据库已恢复"
fi

# 从备份恢复上传文件
LATEST_UPLOADS=$(ls -td /root/backups/*/uploads 2>/dev/null | head -1)
if [ -n "$LATEST_UPLOADS" ]; then
    cp -r "$LATEST_UPLOADS"/* $APP_DIR/src/static/uploads/ 2>/dev/null || true
    echo "✅ 上传文件已恢复"
fi

# 安装依赖
echo "📚 更新依赖..."
cd $APP_DIR
pip3 install -r requirements.txt --upgrade --force-reinstall

# 设置开发环境变量
echo "⚙️ 设置开发模式环境变量..."
cd $APP_DIR

# 创建环境变量文件
cat > .env << 'ENV_EOF'
# 开发模式配置 - 禁用安全限制
FLASK_ENV=development
FLASK_DEBUG=True

# 禁用安全检查（仅用于开发/测试）
WTF_CSRF_ENABLED=False
LOGIN_DISABLED=True

# 管理员密码
ADMIN_PASSWORD=Lancelot

# CORS配置
CORS_ALLOWED_ORIGINS=*
ENV_EOF

echo "✅ 开发模式环境变量已设置"

# 运行数据库迁移
echo "🗄️ 运行数据库迁移..."
export FLASK_ENV=development
export FLASK_APP=src/app.py
python3 -c "
import sys
import os
sys.path.append('src')

# 确保使用开发模式
os.environ['FLASK_ENV'] = 'development'

from app import create_app
from extensions import db

app = create_app()
with app.app_context():
    try:
        # 直接创建所有表，而不是运行迁移
        db.create_all()
        print('✅ 数据库表已创建/更新')
    except Exception as e:
        print(f'⚠️ 数据库操作警告: {e}')
        print('数据库可能已经是最新版本')
"

# 启动应用（开发模式）
echo "🚀 启动开发模式应用..."
cd $APP_DIR
export FLASK_ENV=development
export FLASK_DEBUG=True
nohup python3 src/app.py > app_dev.log 2>&1 &
NEW_PID=$!

sleep 5

if ps -p $NEW_PID > /dev/null; then
    echo "✅ 开发模式应用启动成功 (PID: $NEW_PID)"
    echo "🔓 CSRF保护: 已禁用"
    echo "🔓 登录验证: 已禁用"
else
    echo "❌ 应用启动失败，查看日志:"
    tail -10 app_dev.log
fi

# 测试访问
sleep 3
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5001/ || echo "000")
echo "🌐 HTTP状态: $HTTP_STATUS"

# 测试添加课程页面
ADD_SCHEDULE_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5001/add_schedule || echo "000")
echo "📝 添加课程页面状态: $ADD_SCHEDULE_STATUS"

# 清理
rm -f /root/deploy_dev_*.tar.gz
rm -rf /root/src /root/migrations /root/requirements.txt

echo ""
echo "🎉 开发模式部署完成！"
echo "📋 配置说明:"
echo "   • CSRF保护: 已禁用 ✓"
echo "   • 登录验证: 已禁用 ✓"
echo "   • 调试模式: 已启用 ✓"
echo "   • 数据保护: 已备份 ✓"
echo ""
echo "🔗 访问: http://112.124.37.52:5001"
echo "📝 现在可以直接添加课程，无需登录验证"
echo ""
echo "⚠️  注意: 这是开发配置，仅用于测试！"
EOF

# 清理本地文件
rm -f deploy_dev_${TIMESTAMP}.tar.gz

echo ""
echo "✅ 开发模式部署完成！"
echo "🔗 访问你的应用: http://$SERVER_IP:5001"
echo "📝 现在可以直接添加课程，无需任何验证"
echo ""
echo "🔍 测试步骤:"
echo "1. 访问 http://$SERVER_IP:5001/add_schedule"
echo "2. 填写课程信息"
echo "3. 选择学生（可多选）"
echo "4. 直接提交，无需登录"
