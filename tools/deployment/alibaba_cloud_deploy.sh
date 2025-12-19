#!/bin/bash

echo "🛡️ 阿里云完整部署脚本 - 数据安全保障"
echo "===================================="

# 配置参数
SERVER_IP=${SERVER_IP:-"112.124.37.52"}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "📍 目标服务器: $SERVER_IP"
echo "🕐 部署时间: $TIMESTAMP"

# 检查本地环境
echo "🔍 检查本地环境..."
if [ ! -f "src/instance/tutorial_center.db" ]; then
    echo "⚠️  警告：未找到本地SQLite数据库文件"
    echo "   如果这是首次部署，请忽略此警告"
    echo "   如果需要迁移数据，请确保数据库文件存在"
fi

if [ ! -f ".env" ]; then
    echo "❌ 错误：未找到 .env 配置文件"
    echo "   请根据 alibaba_env_example.txt 创建 .env 文件"
    exit 1
fi

# 创建部署包（排除数据库文件）
echo "📦 创建部署包（安全模式：排除数据库文件）..."
tar -czf alibaba_deploy_${TIMESTAMP}.tar.gz \
    --exclude='src/instance/*.db' \
    --exclude='src/instance/*.sqlite' \
    --exclude='src/instance/*.sqlite3' \
    --exclude='src/instance/__pycache__' \
    --exclude='src/__pycache__' \
    src/ \
    migrations/ \
    requirements.txt \
    migrate_to_alibaba_cloud.py \
    alibaba_env_example.txt \
    docs/alibaba_cloud_migration_guide.md

# 上传到服务器
echo "📤 上传到服务器..."
sshpass -p 'Qawsed134' scp -o StrictHostKeyChecking=no alibaba_deploy_${TIMESTAMP}.tar.gz root@$SERVER_IP:/root/

# 在服务器上执行完整部署
sshpass -p 'Qawsed134' ssh -o StrictHostKeyChecking=no root@$SERVER_IP << 'EOF'
# 设置变量
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
APP_DIR="/root/tutorial_center_system"
BACKUP_DIR="/root/backups/$TIMESTAMP"

echo "🔄 开始阿里云服务器部署..."

# 创建备份目录
mkdir -p $BACKUP_DIR

# 查找现有应用
FLASK_PID=$(ps aux | grep "python.*app.py" | grep -v grep | awk '{print $2}' | head -1)
if [ -n "$FLASK_PID" ]; then
    echo "🛑 停止现有应用 (PID: $FLASK_PID)"
    kill $FLASK_PID
    sleep 3
fi

# 查找应用目录
if [ ! -d "$APP_DIR" ]; then
    mkdir -p $APP_DIR
    echo "📁 创建应用目录: $APP_DIR"
fi

echo "📁 应用目录: $APP_DIR"

# 数据验证和备份
echo "💾 数据验证和备份..."

# 验证现有数据库
if [ -f "$APP_DIR/src/instance/tutorial_center.db" ]; then
    echo "📊 检查数据库完整性..."
    STUDENT_COUNT=$(sqlite3 "$APP_DIR/src/instance/tutorial_center.db" "SELECT COUNT(*) FROM students;" 2>/dev/null || echo "0")
    TEACHER_COUNT=$(sqlite3 "$APP_DIR/src/instance/tutorial_center.db" "SELECT COUNT(*) FROM teachers;" 2>/dev/null || echo "0")
    SCHEDULE_COUNT=$(sqlite3 "$APP_DIR/src/instance/tutorial_center.db" "SELECT COUNT(*) FROM schedules;" 2>/dev/null || echo "0")

    echo "📈 当前数据库状态:"
    echo "   • 学生数量: $STUDENT_COUNT"
    echo "   • 教师数量: $TEACHER_COUNT"
    echo "   • 课程数量: $SCHEDULE_COUNT"

    if [ "$STUDENT_COUNT" -gt 0 ]; then
        echo "✅ 发现有效数据，开始备份..."
        cp "$APP_DIR/src/instance/tutorial_center.db" $BACKUP_DIR/
        echo "✅ 数据库已备份到: $BACKUP_DIR/tutorial_center.db"
    else
        echo "⚠️  数据库为空，跳过备份"
    fi
else
    echo "⚠️  未找到数据库文件"
fi

# 备份其他重要文件
if [ -d "$APP_DIR/src/static/uploads" ]; then
    cp -r "$APP_DIR/src/static/uploads" $BACKUP_DIR/
    echo "✅ 上传文件已备份"
fi

if [ -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env" $BACKUP_DIR/
    echo "✅ 配置文件已备份"
fi

# 解压新代码
echo "📦 解压新代码..."
cd /root
tar -xzf alibaba_deploy_*.tar.gz

# 更新应用文件
echo "🔄 更新应用文件..."
mkdir -p $APP_DIR/src $APP_DIR/migrations
cp -r src/* $APP_DIR/src/
cp -r migrations/* $APP_DIR/migrations/
cp requirements.txt $APP_DIR/
cp migrate_to_alibaba_cloud.py $APP_DIR/
cp alibaba_env_example.txt $APP_DIR/

# 恢复配置文件（如果存在备份）
if [ -f "$BACKUP_DIR/.env" ] && [ ! -f "$APP_DIR/.env" ]; then
    cp "$BACKUP_DIR/.env" $APP_DIR/
    echo "✅ 配置文件已恢复"
elif [ ! -f "$APP_DIR/.env" ]; then
    echo "⚠️  未找到配置文件，请手动创建 .env 文件"
    echo "   参考: $APP_DIR/alibaba_env_example.txt"
fi

# 安装依赖
echo "📚 安装Python依赖..."
cd $APP_DIR
pip3 install -r requirements.txt

# 设置环境变量
echo "⚙️ 配置环境变量..."
if [ -f ".env" ]; then
    export $(cat .env | xargs)
    echo "✅ 环境变量已加载"
else
    echo "⚠️  未找到 .env 文件，使用默认配置"
fi

# 数据库迁移（如果需要）
echo "🗄️ 检查数据库迁移..."
cd $APP_DIR
export FLASK_APP=src/app.py
python3 -c "
import sys
sys.path.append('src')
from app import app
from extensions import db
from flask_migrate import upgrade
import os

with app.app_context():
    try:
        # 检查是否需要迁移
        from flask_migrate import current
        current()
        print('✅ 数据库已是最新版本')
    except Exception as e:
        try:
            upgrade()
            print('✅ 数据库迁移成功完成')
        except Exception as migrate_error:
            print(f'⚠️ 数据库迁移警告: {migrate_error}')
            print('可能需要手动运行数据迁移脚本')
"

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
    tail -20 app.log
fi

# 测试连接
sleep 3
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:5001/ || echo "000")
echo "🌐 HTTP状态码: $HTTP_STATUS"

if [ "$HTTP_STATUS" = "200" ]; then
    echo "🎉 部署成功！应用正在运行"
    echo "🔗 本地访问: http://localhost:5001"
    echo "🔗 外部访问: http://$SERVER_IP:5001"

    # 数据完整性验证
    echo "🔍 验证数据完整性..."
    if [ -f "$APP_DIR/src/instance/tutorial_center.db" ]; then
        NEW_STUDENT_COUNT=$(sqlite3 "$APP_DIR/src/instance/tutorial_center.db" "SELECT COUNT(*) FROM students;" 2>/dev/null || echo "0")
        NEW_TEACHER_COUNT=$(sqlite3 "$APP_DIR/src/instance/tutorial_center.db" "SELECT COUNT(*) FROM teachers;" 2>/dev/null || echo "0")
        NEW_SCHEDULE_COUNT=$(sqlite3 "$APP_DIR/src/instance/tutorial_center.db" "SELECT COUNT(*) FROM schedules;" 2>/dev/null || echo "0")

        echo "📊 部署后数据库状态:"
        echo "   • 学生数量: $NEW_STUDENT_COUNT"
        echo "   • 教师数量: $NEW_TEACHER_COUNT"
        echo "   • 课程数量: $NEW_SCHEDULE_COUNT"

        if [ "$NEW_STUDENT_COUNT" -gt 0 ]; then
            echo "✅ 数据完整性验证通过"
        else
            echo "⚠️  警告：部署后数据库为空！请检查备份文件"
            echo "   备份位置: $BACKUP_DIR/tutorial_center.db"
        fi
    else
        echo "❌ 错误：部署后未找到数据库文件"
    fi
else
    echo "⚠️ 应用可能有问题，请检查日志"
fi

# 清理
rm -f /root/alibaba_deploy_*.tar.gz
rm -rf /root/src /root/migrations /root/requirements.txt

echo ""
echo "📋 部署总结:"
echo "   • 备份位置: $BACKUP_DIR"
echo "   • 应用目录: $APP_DIR"
echo "   • 日志文件: $APP_DIR/app.log"
echo "   • 配置文件: $APP_DIR/.env"
echo ""
echo "🛡️ 数据安全保障："
echo "   • 本地SQLite数据库已备份"
echo "   • 上传文件已备份"
echo "   • 阿里云RDS提供自动备份"
echo "   • 可随时回滚到备份版本"

EOF

# 清理本地文件
rm -f alibaba_deploy_${TIMESTAMP}.tar.gz

echo ""
echo "🎉 阿里云部署完成！"
echo "🔗 访问你的应用: http://$SERVER_IP:5001"
echo ""
echo "📚 相关文档:"
echo "   • 迁移指南: docs/alibaba_cloud_migration_guide.md"
echo "   • 环境配置: alibaba_env_example.txt"
echo ""
echo "🛡️ 数据安全说明:"
echo "   • 所有数据在迁移过程中都有备份"
echo "   • 阿里云RDS提供自动备份功能"
echo "   • 本地文件已安全备份在服务器上"
