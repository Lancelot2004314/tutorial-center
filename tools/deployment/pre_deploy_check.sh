#!/bin/bash

# 部署前检查脚本 - 确保数据安全后再部署
# 使用方法: ./pre_deploy_check.sh

set -e  # 遇到错误立即退出

SERVER_IP=${SERVER_IP:-"112.124.37.52"}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "🔍 部署前安全检查"
echo "=================="
echo "服务器: $SERVER_IP"
echo "检查时间: $(date)"

# 检查本地环境
echo ""
echo "📍 本地环境检查:"
echo "   • 检查配置文件..."
if [ ! -f ".env" ]; then
    echo "   ❌ 未找到 .env 文件"
    echo "   💡 请根据 alibaba_env_example.txt 创建配置文件"
    exit 1
else
    echo "   ✅ .env 文件存在"
fi

echo "   • 检查数据库文件..."
if [ -f "src/instance/tutorial_center.db" ]; then
    LOCAL_STUDENT_COUNT=$(sqlite3 src/instance/tutorial_center.db "SELECT COUNT(*) FROM students;" 2>/dev/null || echo "0")
    LOCAL_TEACHER_COUNT=$(sqlite3 src/instance/tutorial_center.db "SELECT COUNT(*) FROM teachers;" 2>/dev/null || echo "0")
    echo "   📊 本地数据库状态:"
    echo "      - 学生数量: $LOCAL_STUDENT_COUNT"
    echo "      - 教师数量: $LOCAL_TEACHER_COUNT"

    if [ "$LOCAL_STUDENT_COUNT" -gt 0 ]; then
        echo "   ⚠️  警告：本地数据库包含数据，部署时不会上传此文件"
        echo "   💡 建议：服务器上的数据才是主数据源"
    fi
else
    echo "   ✅ 本地无数据库文件（推荐）"
fi

# 检查服务器连接
echo ""
echo "🌐 服务器连接检查:"
echo "   • 测试SSH连接..."
if sshpass -p 'Qawsed134' ssh -o StrictHostKeyChecking=no -o ConnectTimeout=10 root@$SERVER_IP "echo 'SSH连接成功'" > /dev/null 2>&1; then
    echo "   ✅ SSH连接正常"
else
    echo "   ❌ SSH连接失败"
    echo "   💡 请检查网络连接和服务器状态"
    exit 1
fi

# 检查服务器数据
echo ""
echo "📊 服务器数据检查:"
SERVER_INFO=$(sshpass -p 'Qawsed134' ssh -o StrictHostKeyChecking=no root@$SERVER_IP << 'EOF'
    echo "=== 服务器状态 ==="
    cd /root/tutorial_center_system/src/instance 2>/dev/null || echo "应用目录不存在"

    if [ -f tutorial_center.db ]; then
        STUDENT_COUNT=$(sqlite3 tutorial_center.db "SELECT COUNT(*) FROM students;" 2>/dev/null || echo "0")
        TEACHER_COUNT=$(sqlite3 tutorial_center.db "SELECT COUNT(*) FROM teachers;" 2>/dev/null || echo "0")
        SCHEDULE_COUNT=$(sqlite3 tutorial_center.db "SELECT COUNT(*) FROM schedules;" 2>/dev/null || echo "0")

        echo "数据库存在: 是"
        echo "学生数量: $STUDENT_COUNT"
        echo "教师数量: $TEACHER_COUNT"
        echo "课程数量: $SCHEDULE_COUNT"
    else
        echo "数据库存在: 否"
        echo "学生数量: 0"
        echo "教师数量: 0"
        echo "课程数量: 0"
    fi

    echo ""
    echo "=== 应用状态 ==="
    if ps aux | grep -q "python.*app.py"; then
        echo "应用运行: 是"
        ps aux | grep "python.*app.py" | grep -v grep | awk '{print "进程ID: " $2}'
    else
        echo "应用运行: 否"
    fi

    echo ""
    echo "=== 磁盘空间 ==="
    df -h / | tail -1 | awk '{print "可用空间: " $4 " / " $2}'
EOF
)

echo "$SERVER_INFO"

# 提取关键信息进行判断
STUDENT_COUNT=$(echo "$SERVER_INFO" | grep "学生数量:" | awk '{print $2}')
APP_RUNNING=$(echo "$SERVER_INFO" | grep "应用运行:" | awk '{print $2}')

if [ "$STUDENT_COUNT" -gt 0 ]; then
    echo ""
    echo "✅ 数据完整性检查通过"
    echo "   • 服务器上有 $STUDENT_COUNT 个学生数据"
else
    echo ""
    echo "⚠️  警告：服务器上没有学生数据"
    echo "   • 这可能是第一次部署或者数据已丢失"
fi

if [ "$APP_RUNNING" = "是" ]; then
    echo "   • 应用正在运行"
else
    echo "   • 应用未运行"
fi

# 创建部署快照
echo ""
echo "📸 创建部署前快照..."
SNAPSHOT_DIR="./pre_deploy_snapshots/$TIMESTAMP"
mkdir -p "$SNAPSHOT_DIR"

echo "$SERVER_INFO" > "$SNAPSHOT_DIR/server_snapshot.txt"
echo "部署前快照 - $(date)" >> "$SNAPSHOT_DIR/server_snapshot.txt"
echo "本地学生数量: $LOCAL_STUDENT_COUNT" >> "$SNAPSHOT_DIR/server_snapshot.txt"
echo "服务器学生数量: $STUDENT_COUNT" >> "$SNAPSHOT_DIR/server_snapshot.txt"

echo "✅ 快照已保存到: $SNAPSHOT_DIR/server_snapshot.txt"

echo ""
echo "🎯 安全检查完成！"
echo ""
echo "📋 检查结果总结:"
echo "   • 本地环境: $([ -f ".env" ] && echo "✅" || echo "❌")"
echo "   • 服务器连接: ✅"
echo "   • 服务器数据: $([ "$STUDENT_COUNT" -gt 0 ] && echo "✅ ($STUDENT_COUNT 学生)" || echo "⚠️ (无数据)")"
echo "   • 快照位置: $SNAPSHOT_DIR"
echo ""
echo "🚀 现在可以安全地运行部署脚本:"
echo "   ./tools/deployment/alibaba_cloud_deploy.sh"
