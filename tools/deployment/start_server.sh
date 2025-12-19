#!/bin/bash

# 设置环境变量
export SECRET_KEY="dev-secret-key-for-testing"
export FLASK_ENV="development"

# 杀死可能存在的旧进程
pkill -f "python.*app.py" 2>/dev/null

# 等待端口释放
sleep 2

# 启动应用
echo "Starting Tutorial Center System..."
cd src && python app.py 