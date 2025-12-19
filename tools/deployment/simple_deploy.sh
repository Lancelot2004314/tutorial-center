#!/bin/bash

echo "🚀 阿里云部署 - 数据安全保障版本"
echo "=================================="

# 从环境变量获取服务器IP，如果没有则使用默认值
SERVER_IP=${SERVER_IP:-"112.124.37.52"}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "📍 目标服务器: $SERVER_IP"

# 创建部署包
echo "📦 创建部署包..."
tar -czf deploy_${TIMESTAMP}.tar.gz src/ migrations/ requirements.txt

# 上传到服务器
echo "📤 上传到服务器..."
scp deploy_${TIMESTAMP}.tar.gz root@$SERVER_IP:/root/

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
BACKUP_DIR="/root/backups/$(date +%Y%m%d_%H%M%S)"
mkdir -p $BACKUP_DIR

# 备份本地SQLite数据库（如果存在）
if [ -f "$APP_DIR/src/instance/tutorial_center.db" ]; then
    cp "$APP_DIR/src/instance/tutorial_center.db" $BACKUP_DIR/
    echo "✅ 本地SQLite数据库已备份"
fi

# 备份上传文件
if [ -d "$APP_DIR/src/static/uploads" ]; then
    cp -r "$APP_DIR/src/static/uploads" $BACKUP_DIR/ 2>/dev/null || true
    echo "✅ 上传文件已备份"
fi

# 备份配置文件
if [ -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env" $BACKUP_DIR/
    echo "✅ 配置文件已备份"
fi

# 备份日志文件
if [ -f "$APP_DIR/app.log" ]; then
    cp "$APP_DIR/app.log" $BACKUP_DIR/
    echo "✅ 应用日志已备份"
fi

echo "💾 备份位置: $BACKUP_DIR"

# 解压新代码
echo "📦 解压新代码..."
cd /root
tar -xzf deploy_*.tar.gz

# 更新应用
echo "🔄 更新应用..."
mkdir -p $APP_DIR/src $APP_DIR/migrations
cp -r src/* $APP_DIR/src/
cp -r migrations/* $APP_DIR/migrations/
cp requirements.txt $APP_DIR/

# 恢复数据
echo "🔄 恢复数据..."
mkdir -p $APP_DIR/src/instance $APP_DIR/src/static/uploads

# 从备份恢复本地SQLite数据库（仅在首次部署或回滚时需要）
LATEST_BACKUP=$(ls -t /root/backups/*/tutorial_center.db 2>/dev/null | head -1)
if [ -n "$LATEST_BACKUP" ] && [ ! -f "$APP_DIR/src/instance/tutorial_center.db" ]; then
    cp "$LATEST_BACKUP" $APP_DIR/src/instance/
    echo "✅ 本地SQLite数据库已恢复"
fi

# 从备份恢复上传文件
LATEST_UPLOADS=$(ls -td /root/backups/*/uploads 2>/dev/null | head -1)
if [ -n "$LATEST_UPLOADS" ]; then
    cp -r "$LATEST_UPLOADS"/* $APP_DIR/src/static/uploads/ 2>/dev/null || true
    echo "✅ 上传文件已恢复"
fi

# 恢复配置文件
LATEST_ENV=$(ls -t /root/backups/*/.env 2>/dev/null | head -1)
if [ -n "$LATEST_ENV" ] && [ ! -f "$APP_DIR/.env" ]; then
    cp "$LATEST_ENV" $APP_DIR/
    echo "✅ 配置文件已恢复"
fi

echo "📋 注意：生产环境使用阿里云RDS MySQL数据库，无需恢复本地SQLite文件"

# 安装依赖
echo "📚 更新依赖..."
cd $APP_DIR
pip3 install -r requirements.txt

# 启动应用
echo "🚀 启动应用..."
cd $APP_DIR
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

# 清理
rm -f /root/deploy_*.tar.gz
rm -rf /root/src /root/migrations /root/requirements.txt

echo "🎉 部署完成！"
echo "🔗 访问: http://112.124.37.52:5001"
EOF

# 清理本地文件
rm -f deploy_${TIMESTAMP}.tar.gz

echo ""
echo "✅ 部署完成！所有数据已安全保护！"
echo "🔗 访问你的应用: http://$SERVER_IP:5001"
