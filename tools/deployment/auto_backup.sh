#!/bin/bash

# 自动备份脚本 - 定期备份阿里云服务器数据
# 使用方法: ./auto_backup.sh [remote|local]
# remote: 备份阿里云服务器数据到本地
# local: 备份本地数据（如果需要）

set -e  # 遇到错误立即退出

BACKUP_TYPE=${1:-remote}
SERVER_IP=${SERVER_IP:-"112.124.37.52"}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOCAL_BACKUP_DIR="./backups/$TIMESTAMP"

echo "🛡️ 自动备份脚本"
echo "=================="
echo "备份类型: $BACKUP_TYPE"
echo "时间戳: $TIMESTAMP"

if [ "$BACKUP_TYPE" = "remote" ]; then
    echo "📡 从阿里云服务器备份数据..."

    # 创建本地备份目录
    mkdir -p "$LOCAL_BACKUP_DIR"

    # 从服务器获取数据库信息
    echo "📊 获取服务器数据库信息..."
    sshpass -p 'Qawsed134' ssh -o StrictHostKeyChecking=no root@$SERVER_IP << EOF > "$LOCAL_BACKUP_DIR/server_info.txt"
        echo "=== 服务器信息 ==="
        date
        echo ""
        echo "=== 数据库统计 ==="
        cd /root/tutorial_center_system/src/instance
        if [ -f tutorial_center.db ]; then
            echo "学生数量: \$(sqlite3 tutorial_center.db 'SELECT COUNT(*) FROM students;')"
            echo "教师数量: \$(sqlite3 tutorial_center.db 'SELECT COUNT(*) FROM teachers;')"
            echo "课程数量: \$(sqlite3 tutorial_center.db 'SELECT COUNT(*) FROM schedules;')"
            echo "教室数量: \$(sqlite3 tutorial_center.db 'SELECT COUNT(*) FROM classrooms;')"
        else
            echo "数据库文件不存在"
        fi
        echo ""
        echo "=== 磁盘使用情况 ==="
        df -h / | tail -1
        echo ""
        echo "=== 应用状态 ==="
        ps aux | grep "python.*app.py" | grep -v grep || echo "应用未运行"
EOF

    # 下载数据库文件
    echo "⬇️ 下载数据库文件..."
    sshpass -p 'Qawsed134' scp -o StrictHostKeyChecking=no root@$SERVER_IP:/root/tutorial_center_system/src/instance/tutorial_center.db "$LOCAL_BACKUP_DIR/" 2>/dev/null || echo "⚠️ 数据库文件下载失败"

    # 下载配置文件
    echo "⬇️ 下载配置文件..."
    sshpass -p 'Qawsed134' scp -o StrictHostKeyChecking=no root@$SERVER_IP:/root/tutorial_center_system/.env "$LOCAL_BACKUP_DIR/" 2>/dev/null || echo "⚠️ 配置文件下载失败"

    # 验证备份
    if [ -f "$LOCAL_BACKUP_DIR/tutorial_center.db" ]; then
        LOCAL_STUDENT_COUNT=$(sqlite3 "$LOCAL_BACKUP_DIR/tutorial_center.db" "SELECT COUNT(*) FROM students;" 2>/dev/null || echo "0")
        echo "✅ 备份验证成功"
        echo "   本地学生数量: $LOCAL_STUDENT_COUNT"
    else
        echo "⚠️  备份文件不存在或不完整"
    fi

elif [ "$BACKUP_TYPE" = "local" ]; then
    echo "💻 备份本地数据..."

    mkdir -p "$LOCAL_BACKUP_DIR"

    # 备份本地文件
    if [ -f "src/instance/tutorial_center.db" ]; then
        cp src/instance/tutorial_center.db "$LOCAL_BACKUP_DIR/"
        echo "✅ 本地数据库已备份"
    fi

    if [ -f ".env" ]; then
        cp .env "$LOCAL_BACKUP_DIR/"
        echo "✅ 本地配置已备份"
    fi

else
    echo "❌ 无效的备份类型: $BACKUP_TYPE"
    echo "使用方法: $0 [remote|local]"
    exit 1
fi

# 清理旧备份（保留最近7天的备份）
echo "🧹 清理旧备份..."
find ./backups -type d -mtime +7 -exec rm -rf {} + 2>/dev/null || true

echo ""
echo "📋 备份总结:"
echo "   • 备份位置: $LOCAL_BACKUP_DIR"
echo "   • 备份时间: $(date)"
echo "   • 备份类型: $BACKUP_TYPE"

# 创建备份清单
echo "=== 备份清单 ===" > "$LOCAL_BACKUP_DIR/manifest.txt"
echo "备份时间: $(date)" >> "$LOCAL_BACKUP_DIR/manifest.txt"
echo "备份类型: $BACKUP_TYPE" >> "$LOCAL_BACKUP_DIR/manifest.txt"
echo "服务器: $SERVER_IP" >> "$LOCAL_BACKUP_DIR/manifest.txt"
ls -la "$LOCAL_BACKUP_DIR" >> "$LOCAL_BACKUP_DIR/manifest.txt"

echo "✅ 备份完成！"
echo "📄 查看备份清单: $LOCAL_BACKUP_DIR/manifest.txt"
