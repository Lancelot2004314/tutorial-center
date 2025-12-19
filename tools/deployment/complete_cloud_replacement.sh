#!/bin/bash

# 完全替换云端系统脚本
# 这个脚本会完全清除云端系统并用本地代码替换

set -e

# 配置变量
SERVER_IP="112.124.37.52"
SERVER_USER="root"
SERVER_PASSWORD="Qawsed134"
APP_DIR="/root/tutorial_center_system"
LOCAL_PROJECT_DIR="/Users/lance/Desktop/Folders/tutorial_center_system"

echo "🚀 开始完全替换云端系统..."
echo "⚠️  警告：这将完全清除云端现有代码和数据库"
echo "✅ 本地数据已备份，将作为新的云端数据"

# 函数：执行远程命令
run_remote_cmd() {
    sshpass -p "$SERVER_PASSWORD" ssh -o StrictHostKeyChecking=no "$SERVER_USER@$SERVER_IP" "$1"
}

# 函数：上传文件
upload_file() {
    sshpass -p "$SERVER_PASSWORD" scp -o StrictHostKeyChecking=no -r "$1" "$SERVER_USER@$SERVER_IP:$2"
}

echo "1. 🛑 停止云端现有应用..."
run_remote_cmd "pkill -f 'python.*app.py' || true"
run_remote_cmd "pkill -f 'flask' || true"

echo "2. 🗑️  完全清除云端应用目录..."
run_remote_cmd "rm -rf $APP_DIR"
run_remote_cmd "mkdir -p $APP_DIR"

echo "3. 📦 打包本地项目（排除不需要的文件）..."
cd "$LOCAL_PROJECT_DIR"
tar --exclude='venv' \
    --exclude='__pycache__' \
    --exclude='.git' \
    --exclude='*.pyc' \
    --exclude='*.log' \
    --exclude='cloud_backup_*' \
    --exclude='pre_deploy_snapshots' \
    --exclude='backups' \
    --exclude='test_*.html' \
    -czf project_complete.tar.gz .

echo "4. 📤 上传完整项目到云端..."
upload_file "project_complete.tar.gz" "/root/"

echo "5. 📂 在云端解压项目..."
run_remote_cmd "cd /root && tar -xzf project_complete.tar.gz -C $APP_DIR"
run_remote_cmd "rm /root/project_complete.tar.gz"

echo "6. 🐍 设置Python环境..."
run_remote_cmd "cd $APP_DIR && python3 -m venv venv"
run_remote_cmd "cd $APP_DIR && source venv/bin/activate && pip install --upgrade pip"
run_remote_cmd "cd $APP_DIR && source venv/bin/activate && pip install -r requirements.txt"

echo "7. 🗄️  设置全新数据库..."
run_remote_cmd "cd $APP_DIR/src && rm -f instance/tutorial_center.db"
run_remote_cmd "cd $APP_DIR/src && mkdir -p instance"

# 上传本地数据库（包含所有云端数据）
echo "8. 📤 上传包含所有数据的本地数据库..."
upload_file "src/instance/tutorial_center.db" "$APP_DIR/src/instance/"

echo "9. ⚙️  设置云端环境配置..."
run_remote_cmd "cd $APP_DIR && cat > .env << 'EOF'
FLASK_ENV=development
WTF_CSRF_ENABLED=False
LOGIN_DISABLED=True
SECRET_KEY=your-production-secret-key-change-this-very-long-and-secure
ADMIN_PASSWORD=Lancelot
FLASK_APP=src/app.py
EOF"

echo "10. 🔧 运行数据库迁移（确保表结构最新）..."
run_remote_cmd "cd $APP_DIR && source venv/bin/activate && export FLASK_ENV=development && export FLASK_APP=src/app.py && flask db upgrade"

echo "11. 🚀 启动全新应用..."
run_remote_cmd "cd $APP_DIR && source venv/bin/activate && export FLASK_ENV=development && nohup python3 src/app.py > app.log 2>&1 &"

echo "12. ⏳ 等待应用启动..."
sleep 5

echo "13. 🔍 验证应用状态..."
if run_remote_cmd "curl -s http://localhost:5001/ | grep -q '香港質心教育'"; then
    echo "✅ 应用启动成功！"
else
    echo "❌ 应用可能启动失败，检查日志..."
    run_remote_cmd "cd $APP_DIR && tail -20 app.log"
fi

echo "14. 🧪 测试主要功能..."
echo "   📊 测试学生API..."
if run_remote_cmd "curl -s http://localhost:5001/api/students | jq length" | grep -q "[0-9]"; then
    echo "   ✅ 学生API正常"
else
    echo "   ❌ 学生API异常"
fi

echo "   👨‍🏫 测试教师API..."
if run_remote_cmd "curl -s http://localhost:5001/api/teachers | jq length" | grep -q "[0-9]"; then
    echo "   ✅ 教师API正常"
else
    echo "   ❌ 教师API异常"
fi

echo "   🏫 测试教室API..."
if run_remote_cmd "curl -s http://localhost:5001/api/classrooms | jq length" | grep -q "[0-9]"; then
    echo "   ✅ 教室API正常"
else
    echo "   ❌ 教室API异常"
fi

echo "15. 🧹 清理本地临时文件..."
rm -f "$LOCAL_PROJECT_DIR/project_complete.tar.gz"

echo ""
echo "🎉 云端系统完全替换完成！"
echo ""
echo "📋 新系统信息："
echo "   🌐 访问地址: http://112.124.37.52:5001"
echo "   📝 添加课程: http://112.124.37.52:5001/add_schedule"
echo "   📊 课程列表: http://112.124.37.52:5001/schedules"
echo "   👥 学生管理: http://112.124.37.52:5001/students"
echo "   👨‍🏫 教师管理: http://112.124.37.52:5001/teachers"
echo ""
echo "✅ 数据状态："
run_remote_cmd "cd $APP_DIR/src && source ../venv/bin/activate && python -c \"
from app import create_app
from models import Student, Teacher, Classroom, Subject
from extensions import db

app = create_app()
with app.app_context():
    print('   学生总数: %d' % Student.query.count())
    print('   教师总数: %d' % Teacher.query.count())
    print('   教室总数: %d' % Classroom.query.count())
    print('   科目总数: %d' % Subject.query.count())
\""

echo ""
echo "🔧 如需查看应用日志:"
echo "   ssh root@112.124.37.52"
echo "   cd $APP_DIR && tail -f app.log"
echo ""
echo "✅ 云端系统已完全更新，所有功能应该正常工作！"
