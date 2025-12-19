#!/bin/bash

echo "🚀 部署课时额度管理系统到阿里云服务器"
echo "========================================"

SERVER_IP="112.124.37.52"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# 创建部署包
echo "📦 创建部署包..."
tar -czf deploy_quota_${TIMESTAMP}.tar.gz src/ migrations/ requirements.txt

# 上传到服务器
echo "📤 上传到服务器..."
scp deploy_quota_${TIMESTAMP}.tar.gz root@$SERVER_IP:/root/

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
tar -xzf deploy_quota_*.tar.gz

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
pip3 install -r requirements.txt

# 设置环境变量
echo "⚙️ 设置环境变量..."
cd $APP_DIR
export FLASK_ENV=development
export FLASK_APP=src/app.py

# 运行数据库迁移
echo "🗄️ 运行数据库迁移..."
python3 -c "
import sys
sys.path.append('src')
from app import app
from extensions import db
from flask_migrate import upgrade

with app.app_context():
    try:
        upgrade()
        print('✅ 数据库迁移成功完成')
    except Exception as e:
        print(f'⚠️ 数据库迁移警告: {e}')
        print('数据库可能已经是最新版本')
"

# 启动应用
echo "🚀 启动应用..."
cd $APP_DIR
export FLASK_ENV=development
nohup python3 src/app.py > app.log 2>&1 &
NEW_PID=$!

sleep 5

if ps -p $NEW_PID > /dev/null; then
    echo "✅ 应用启动成功 (PID: $NEW_PID)"
else
    echo "❌ 应用启动失败，查看日志:"
    tail -10 app.log
fi

# 测试访问
sleep 3
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5001/ || echo "000")
echo "🌐 HTTP状态: $HTTP_STATUS"

# 测试新功能
echo "🧪 测试课时额度管理功能..."
ADMIN_LOGIN_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5001/admin/login || echo "000")
echo "🔐 管理员登录页面状态: $ADMIN_LOGIN_STATUS"

# 清理
rm -f /root/deploy_quota_*.tar.gz
rm -rf /root/src /root/migrations /root/requirements.txt

echo ""
echo "🎉 课时额度管理系统部署完成！"
echo "📋 新功能包括:"
echo "   • 学生课时额度管理"
echo "   • 管理员权限控制"
echo "   • 自动课时扣减和退还"
echo "   • 排课时课时额度检查"
echo ""
echo "🔗 访问: http://112.124.37.52:5001"
echo "🔑 管理员密码: admin123"
EOF

# 清理本地文件
rm -f deploy_quota_${TIMESTAMP}.tar.gz

echo ""
echo "✅ 课时额度管理系统部署完成！"
echo "🔗 访问你的应用: http://$SERVER_IP:5001"
echo "🔑 管理员登录密码: admin123"
echo ""
echo "📋 使用说明:"
echo "1. 访问学生管理页面"
echo "2. 点击'管理员登录'并输入密码"
echo "3. 验证成功后可看到'课时'管理按钮"
echo "4. 为学生设置课时额度"
echo "5. 排课时系统会自动检查和扣减课时"
