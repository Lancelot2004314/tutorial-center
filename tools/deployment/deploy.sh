#!/bin/bash

# 一键安全部署脚本
# 使用方法: ./deploy.sh

set -e  # 遇到错误立即退出

echo "🚀 一键安全部署脚本"
echo "=================="
echo "开始时间: $(date)"
echo ""

# 步骤1: 部署前检查
echo "📋 步骤1: 部署前安全检查..."
if [ ! -f "./pre_deploy_check.sh" ]; then
    echo "❌ 错误：找不到部署前检查脚本"
    exit 1
fi

./pre_deploy_check.sh

echo ""
echo "✅ 步骤1完成"
echo ""

# 步骤2: 确认继续
echo "⚠️  请确认是否继续部署？(y/N)"
read -r response
if [[ ! "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
    echo "❌ 部署已取消"
    exit 0
fi

echo ""
echo "📦 步骤2: 开始安全部署..."
if [ ! -f "./alibaba_cloud_deploy.sh" ]; then
    echo "❌ 错误：找不到部署脚本"
    exit 1
fi

./alibaba_cloud_deploy.sh

echo ""
echo "✅ 步骤2完成"
echo ""

# 步骤3: 部署后备份
echo "💾 步骤3: 部署后数据备份..."
if [ ! -f "./auto_backup.sh" ]; then
    echo "❌ 错误：找不到备份脚本"
    exit 1
fi

./auto_backup.sh remote

echo ""
echo "✅ 步骤3完成"
echo ""

# 完成
echo "🎉 部署流程完成！"
echo "=================="
echo "完成时间: $(date)"
echo ""
echo "📋 部署总结:"
echo "   ✅ 部署前检查通过"
echo "   ✅ 安全部署完成"
echo "   ✅ 数据备份完成"
echo ""
echo "🔗 访问你的应用:"
echo "   http://112.124.37.52:5001"
echo ""
echo "📁 备份文件位置:"
echo "   ./backups/$(date +%Y%m%d)_*/"
echo ""
echo "🛡️ 数据安全保障:"
echo "   • 服务器数据已备份"
echo "   • 本地有完整备份副本"
echo "   • 可随时回滚到之前版本"
