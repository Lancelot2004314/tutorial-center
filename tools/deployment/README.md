# 🔒 安全部署指南

## 📋 概述

为了防止数据丢失，我们实施了多层数据保护机制：

1. **部署前不打包数据库文件**
2. **自动数据验证和备份**
3. **部署后数据完整性检查**
4. **定期自动备份**

## 🚀 安全部署流程

### 方式1: 一键安全部署（推荐）
```bash
# 一键完成所有安全部署步骤
./tools/deployment/deploy.sh
```

此脚本会自动执行：
1. 部署前安全检查
2. 安全部署
3. 部署后数据备份

### 方式2: 手动分步部署

#### 步骤1: 部署前检查
```bash
# 运行部署前检查，确保一切正常
./tools/deployment/pre_deploy_check.sh
```

此脚本会：
- ✅ 检查本地配置文件
- ✅ 验证服务器连接
- ✅ 检查服务器数据完整性
- ✅ 创建部署前快照

#### 步骤2: 安全部署
```bash
# 运行修改后的安全部署脚本
./tools/deployment/alibaba_cloud_deploy.sh
```

新特性：
- 🚫 **不打包本地数据库文件**
- 📊 **自动验证服务器数据**
- 💾 **智能备份机制**
- 🔍 **部署后数据完整性检查**

#### 步骤3: 定期备份
```bash
# 从服务器备份数据到本地
./tools/deployment/auto_backup.sh remote

# 或者备份本地数据
./tools/deployment/auto_backup.sh local
```

### 方式3: 设置定时备份
```bash
# 设置每天自动备份（可选）
./tools/deployment/setup_cron_backup.sh
```

## 📁 文件说明

- `deploy.sh` - **一键安全部署脚本**（推荐使用）
- `alibaba_cloud_deploy.sh` - 主部署脚本（已修改为安全模式）
- `pre_deploy_check.sh` - 部署前安全检查脚本
- `auto_backup.sh` - 自动备份脚本
- `setup_cron_backup.sh` - 设置定时备份脚本
- `README.md` - 本文档

## 🛡️ 数据保护机制

### 1. 数据库文件保护
- 部署时自动排除所有数据库文件 (`*.db`, `*.sqlite`, `*.sqlite3`)
- 使用服务器上的数据库作为唯一数据源

### 2. 自动备份
- 部署前自动备份服务器数据
- 保留最近7天的备份文件
- 支持远程和本地备份

### 3. 数据验证
- 部署前检查数据完整性
- 部署后验证数据是否丢失
- 提供详细的统计信息

### 4. 快照机制
- 每次部署前创建服务器快照
- 记录关键数据统计信息
- 便于问题排查和回滚

## 📊 备份文件结构

```
backups/
├── 20240909_173412/          # 备份目录（按时间戳命名）
│   ├── tutorial_center.db    # 数据库备份
│   ├── .env                  # 配置文件备份
│   └── manifest.txt          # 备份清单
└── ...

pre_deploy_snapshots/
├── 20240909_173400/          # 部署前快照
│   └── server_snapshot.txt   # 服务器状态快照
└── ...
```

## 🚨 故障排除

### 数据丢失怎么办？
1. 检查最新的备份文件：`./backups/`
2. 恢复数据库：
   ```bash
   # 复制备份到服务器
   scp ./backups/LATEST/tutorial_center.db root@112.124.37.52:/root/tutorial_center_system/src/instance/

   # 重启应用
   ssh root@112.124.37.52 "cd /root/tutorial_center_system && python3 src/app.py"
   ```

### 部署失败怎么办？
1. 查看部署日志
2. 检查快照文件了解部署前状态
3. 从备份恢复数据

## 📞 联系支持

如果遇到问题，请提供：
- 部署时间戳
- 错误信息
- 快照文件内容
- 备份文件清单

---

## 🔄 快速部署命令

```bash
# 完整安全部署流程
./tools/deployment/pre_deploy_check.sh
./tools/deployment/alibaba_cloud_deploy.sh
./tools/deployment/auto_backup.sh remote
```

**记住：安全第一，数据无价！** 🛡️
