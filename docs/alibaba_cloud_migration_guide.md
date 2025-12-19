# 🚀 阿里云迁移完整指南 - 数据安全第一

## 📋 概述

本指南将帮助您将辅导中心系统完整迁移到阿里云，确保数据安全无丢失。

## 🎯 迁移目标

- ✅ 数据完整迁移（SQLite → 阿里云RDS MySQL）
- ✅ 应用稳定运行（阿里云ECS）
- ✅ 文件安全存储（阿里云OSS）
- ✅ 自动备份恢复
- ✅ 生产环境优化

---

## 📝 准备工作

### 1. 阿里云资源准备

#### RDS MySQL数据库
```bash
# 推荐配置
实例规格：1核2G（起步）
存储空间：20GB SSD（可扩展）
数据库版本：MySQL 8.0
```

#### ECS服务器
```bash
# 推荐配置
实例规格：2核4G（轻量服务器）
操作系统：Ubuntu 20.04
存储空间：40GB SSD
```

#### OSS对象存储（可选）
```bash
# 用于文件存储
地域：杭州
存储类型：标准存储
```

### 2. 本地环境准备

```bash
# 安装数据迁移依赖
pip install pymysql

# 验证本地数据库
ls -la src/instance/tutorial_center.db
```

---

## 🗄️ 第一步：数据迁移

### 自动迁移脚本

```bash
# 运行迁移脚本
python migrate_to_alibaba_cloud.py
```

### 手动迁移（备选方案）

```bash
# 1. 导出SQLite数据
sqlite3 src/instance/tutorial_center.db .dump > backup.sql

# 2. 转换为MySQL格式（需要手动调整）
# 注意：需要处理自增字段、数据类型等差异

# 3. 导入到阿里云RDS
mysql -h your-rds-host -u username -p database < converted_mysql.sql
```

---

## ⚙️ 第二步：配置阿里云环境

### 1. 创建环境配置文件

```bash
# 复制环境配置模板
cp alibaba_env_example.txt .env

# 编辑配置文件
nano .env
```

### 2. 环境变量配置

```bash
# 数据库配置
DB_HOST=rm-xxxxxx.mysql.rds.aliyuncs.com
DB_PORT=3306
DB_NAME=tutorial_center
DB_USER=tutorial_user
DB_PASSWORD=your_secure_password

# 应用配置
FLASK_ENV=production
SECRET_KEY=your-very-secure-secret-key-here

# 阿里云OSS（可选）
OSS_ACCESS_KEY_ID=your_access_key
OSS_ACCESS_KEY_SECRET=your_secret_key
OSS_BUCKET_NAME=your-bucket
OSS_ENDPOINT=oss-cn-hangzhou.aliyuncs.com
```

### 3. 服务器环境配置

```bash
# 在阿里云ECS上设置环境变量
sudo nano /etc/environment
# 添加：
# DB_HOST=rm-xxxxxx.mysql.rds.aliyuncs.com
# DB_USER=tutorial_user
# DB_PASSWORD=your_password
# FLASK_ENV=production
```

---

## 🚀 第三步：部署应用

### 使用更新后的部署脚本

```bash
# 设置服务器IP
export SERVER_IP=your-ecs-ip

# 运行部署脚本
bash deployment/simple_deploy.sh
```

### 手动部署验证

```bash
# 1. 上传代码到服务器
scp -r src/ root@your-ecs-ip:/root/tutorial_center_system/

# 2. 在服务器上安装依赖
ssh root@your-ecs-ip
cd /root/tutorial_center_system
pip3 install -r requirements.txt

# 3. 设置环境变量
export FLASK_ENV=production
export DB_HOST=your-rds-host
export DB_USER=your-username
export DB_PASSWORD=your-password

# 4. 运行数据库迁移
python3 -c "
import sys
sys.path.append('src')
from app import app
from extensions import db
from flask_migrate import upgrade

with app.app_context():
    upgrade()
    print('✅ 数据库迁移完成')
"

# 5. 启动应用
nohup python3 src/app.py > app.log 2>&1 &
```

---

## 🔒 第四步：数据安全保障

### 自动备份策略

```bash
# 阿里云RDS自动备份
# 在控制台设置：
# - 备份周期：每天
# - 保留时间：7天
# - 备份时间：02:00-06:00
```

### 文件备份脚本

```bash
#!/bin/bash
# 文件备份脚本
BACKUP_DIR="/root/backups/$(date +%Y%m%d_%H%M%S)"
mkdir -p $BACKUP_DIR

# 备份上传文件
cp -r /root/tutorial_center_system/src/static/uploads $BACKUP_DIR/

# 备份配置文件
cp /root/tutorial_center_system/.env $BACKUP_DIR/

# 压缩备份
tar -czf ${BACKUP_DIR}.tar.gz $BACKUP_DIR
```

### 监控和告警

```bash
# 设置阿里云监控
# - CPU使用率 > 80%
# - 内存使用率 > 80%
# - 磁盘使用率 > 80%
# - 应用进程异常
```

---

## 🧪 第五步：测试验证

### 功能测试清单

- [ ] 数据库连接正常
- [ ] 用户登录功能
- [ ] 学生管理功能
- [ ] 课程安排功能
- [ ] 文件上传功能
- [ ] 数据导出功能

### 性能测试

```bash
# 压力测试
ab -n 1000 -c 10 http://your-domain.com/

# 数据库连接测试
python3 -c "
import pymysql
conn = pymysql.connect(host='your-rds-host', user='username', password='password', database='tutorial_center')
print('✅ 数据库连接成功')
conn.close()
"
```

---

## 🔧 维护和监控

### 日志监控

```bash
# 查看应用日志
tail -f /root/tutorial_center_system/app.log

# 查看系统日志
tail -f /var/log/syslog
```

### 性能监控

```bash
# 系统资源监控
htop
df -h
free -h

# 数据库监控
mysql -h your-rds-host -u username -p -e "SHOW PROCESSLIST;"
```

### 定期维护

```bash
# 每周任务
- 检查磁盘空间
- 清理旧日志文件
- 更新系统补丁
- 验证备份完整性

# 每月任务
- 数据库性能优化
- 安全更新
- 备份验证
```

---

## 🚨 故障排除

### 常见问题

#### 1. 数据库连接失败
```bash
# 检查网络连接
ping your-rds-host

# 检查安全组设置
# 确保ECS可以访问RDS的3306端口

# 验证连接参数
mysql -h your-rds-host -P 3306 -u username -p
```

#### 2. 应用启动失败
```bash
# 查看详细错误日志
tail -100 /root/tutorial_center_system/app.log

# 检查Python环境
python3 --version
pip3 list | grep flask

# 验证配置文件
cat /root/tutorial_center_system/.env
```

#### 3. 数据迁移失败
```bash
# 检查SQLite文件
ls -la src/instance/tutorial_center.db

# 验证MySQL权限
mysql -h your-rds-host -u username -p -e "SHOW GRANTS;"

# 重新运行迁移脚本
python3 migrate_to_alibaba_cloud.py
```

---

## 📞 技术支持

如遇到问题，请：

1. 查看本文档的故障排除部分
2. 检查阿里云控制台的监控信息
3. 查看应用和系统日志
4. 联系技术支持团队

---

## ✅ 迁移完成检查清单

- [ ] 阿里云RDS数据库创建完成
- [ ] ECS服务器配置完成
- [ ] 数据迁移脚本运行成功
- [ ] 环境变量配置正确
- [ ] 应用部署成功
- [ ] 备份策略设置完成
- [ ] 功能测试通过
- [ ] 监控告警配置完成

🎉 **恭喜！您的辅导中心系统已成功迁移到阿里云，数据安全有保障！**
