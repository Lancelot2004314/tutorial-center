#!/bin/bash

# 设置定时备份脚本
# 此脚本会设置每天凌晨2点自动备份阿里云服务器数据

CRON_JOB="0 2 * * * cd /Users/lance/Desktop/Folders/tutorial_center_system && ./tools/deployment/auto_backup.sh remote"

echo "⏰ 设置定时备份任务"
echo "=================="

# 检查是否已存在相同的cron任务
EXISTING_CRON=$(crontab -l 2>/dev/null | grep "auto_backup.sh" || echo "")

if [ -n "$EXISTING_CRON" ]; then
    echo "⚠️  发现已存在的备份任务:"
    echo "$EXISTING_CRON"
    echo ""
    echo "是否要替换？(y/N)"
    read -r response
    if [[ ! "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
        echo "❌ 操作取消"
        exit 0
    fi
fi

# 添加新的cron任务
echo "📝 添加定时备份任务..."
echo "任务时间: 每天凌晨2:00"
echo "备份类型: 从阿里云服务器备份数据到本地"

# 获取当前crontab内容
CURRENT_CRONTAB=$(crontab -l 2>/dev/null)

# 如果已有内容，添加换行符
if [ -n "$CURRENT_CRONTAB" ]; then
    CURRENT_CRONTAB="$CURRENT_CRONTAB
"
fi

# 添加新任务
NEW_CRONTAB="${CURRENT_CRONTAB}# Tutorial Center Auto Backup - Daily at 2:00 AM
${CRON_JOB}"

# 设置新的crontab
echo "$NEW_CRONTAB" | crontab -

echo "✅ 定时备份任务已设置！"
echo ""
echo "📋 任务详情:"
echo "   • 执行时间: 每天凌晨2:00"
echo "   • 备份脚本: ./tools/deployment/auto_backup.sh remote"
echo "   • 备份位置: ./backups/YYYYMMDD_HHMMSS/"
echo ""
echo "🔍 查看当前定时任务:"
echo "   crontab -l"
echo ""
echo "🛑 如需停止定时备份:"
echo "   crontab -e  # 然后删除相关行"
echo ""
echo "📊 备份文件将保留7天，过期自动清理"
