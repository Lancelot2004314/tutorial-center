## 运维速查（长期可用）

### 访问地址
- 外网（给所有人）: http://112.124.37.52:5001
- 本地开发预览: http://127.0.0.1:5002（无重载模式示例见下）

### 数据库
- 生产库路径: `/root/src/instance/tutorial_center.db`
- 备份存放: `/root/backup_YYYY-MM-DD_HHMMSS.db`
- 查看最近备份
```bash
ls -lt /root/backup_*.db | head
```

## 核心功能与近期改动
- 教师课表: 支持直接选日期与“上一周/下一周”
- 总课表: 默认更紧凑，支持“缩小/放大”按钮
- 教师卡片“最近课程”: 优先显示“现在之后最近的一节”，无未来课程时显示最近一节已上课程
- 课程安排: 单删/批量删稳定，登录过期会提示并跳到登录
- 学生报读资料导入: 学生管理 → 导入资料，支持 CSV 链接或本地上传，预览后导入

## 本地开发
```bash
cd /Users/lance/Desktop/Folders/tutorial_center_system
source venv/bin/activate
python - << 'PY'
from src.app import app
app.run(host='0.0.0.0', port=5002, debug=True, use_reloader=False)
PY
# 打开 http://127.0.0.1:5002
```

## 云端无损更新（不改表结构）
1) 备份数据库（云端执行）
```bash
ssh root@112.124.37.52
pkill -f "python3 app_complete_fixed.py" || true
TS=$(date +%F_%H%M%S)
cp /root/src/instance/tutorial_center.db /root/backup_${TS}.db
ls -lh /root/backup_${TS}.db
exit
```
2) 同步最新代码（本机执行，scp 全量覆盖 `src/`）
```bash
scp -r /Users/lance/Desktop/Folders/tutorial_center_system/src root@112.124.37.52:/root/
```
3) 重启与健康检查（云端执行）
```bash
ssh root@112.124.37.52
cd /root/src
nohup python3 app_complete_fixed.py > /var/log/tutorial_center_fixed.log 2>&1 &
sleep 2
curl -sS http://127.0.0.1:5001/health
tail -n 50 /var/log/tutorial_center_fixed.log
exit
```

## 年级标准化部署（数据库结构变更）
**⚠️ 重要：此更新涉及数据库结构变更，请谨慎操作**

### 部署前准备
1) **备份数据库**
```bash
ssh root@112.124.37.52
pkill -f "python3 app_complete_fixed.py" || true
TS=$(date +%F_%H%M%S)
cp /root/src/instance/tutorial_center.db /root/backup_before_grade_standardization_${TS}.db
ls -lh /root/backup_before_grade_standardization_${TS}.db
```

2) **同步最新代码**
```bash
# 本机执行
scp -r /Users/lance/Desktop/Folders/tutorial_center_system/src root@112.124.37.52:/root/
scp /Users/lance/Desktop/Folders/tutorial_center_system/scripts/normalize_grade_levels.py root@112.124.37.52:/root/
```

### 执行标准化迁移
3) **运行数据库迁移**
```bash
ssh root@112.124.37.52
cd /root
source venv/bin/activate
cd src
FLASK_APP=app.py flask db upgrade
```

4) **执行数据清洗（可选，建议执行）**
```bash
# 预览模式（推荐先执行）
python3 /root/scripts/normalize_grade_levels.py --dry-run

# 执行模式（确认无误后执行）
python3 /root/scripts/normalize_grade_levels.py --execute
```

5) **重启服务**
```bash
cd /root/src
nohup python3 app_complete_fixed.py > /var/log/tutorial_center_fixed.log 2>&1 &
sleep 3
curl -sS http://127.0.0.1:5001/health
```

### 验证部署
6) **功能验证**
- 访问学生管理页面，检查年级字段是否显示为下拉选择框
- 尝试添加新学生，确保年级只能选择标准值
- 检查现有学生记录的年级显示是否正确

7) **数据一致性检查**
```bash
# 检查数据库中的年级值是否都为标准格式
sqlite3 /root/src/instance/tutorial_center.db "SELECT grade_level, COUNT(*) FROM students GROUP BY grade_level;"
```

### 回滚方案（异常时）
```bash
ssh root@112.124.37.52
pkill -f "python3 app_complete_fixed.py" || true

# 回滚数据库
cp /root/backup_before_grade_standardization_YYYY-MM-DD_HHMMSS.db /root/src/instance/tutorial_center.db

# 回滚代码（如果需要）
# git checkout <previous_commit> 或重新上传旧版代码

# 重启服务
cd /root/src
nohup python3 app_complete_fixed.py > /var/log/tutorial_center_fixed.log 2>&1 &
```

### 年级标准化说明
- **标准年级**：小一、小二、小三、小四、小五、小六、中一、中二、中三、中四、中五、中六
- **映射支持**：自动转换 p1/P1/form1/F1/初一 等各种变体为标准格式
- **向下兼容**：无法映射的年级会保持原值并生成报告
- **数据报告**：清洗脚本会生成详细的变更报告和无法映射记录的CSV文件

## 回滚（异常时）
```bash
ssh root@112.124.37.52
pkill -f "python3 app_complete_fixed.py" || true
cp /root/backup_YYYY-MM-DD_HHMMSS.db /root/src/instance/tutorial_center.db
cd /root/src
nohup python3 app_complete_fixed.py > /var/log/tutorial_center_fixed.log 2>&1 &
```

## 他人访问与账号
- 直接使用外网地址 http://112.124.37.52:5001
- 建议为每位老师创建独立账号（不要共用管理员）

## 学生导入（CSV）
- 页面入口: 学生管理 → 导入资料
- 支持: 粘贴 CSV 链接 或 上传本地 CSV；会预览前 20 行
- 兼容常见列名: 姓名/学生姓名、年级/年級、学校/學校、电话/手机/微信/wechat/contact

## 故障快速排查
- 5001 打不开（云端）
```bash
curl -I http://112.124.37.52:5001
ssh root@112.124.37.52 'tail -n 100 /var/log/tutorial_center_fixed.log'
```
- 本地端口卡住
  - 避免 Debug 自动重载造成双进程；使用 `use_reloader=False` 或换 5002 端口
- 删除失败
  - 确认是否已登录；前端会在登录过期时提示并跳转登录

## 常用命令速记
```bash
# 查看服务进程（云端）
ps aux | grep app_complete_fixed.py | grep -v grep

# 检查端口（云端）
ss -lntp | grep :5001 || netstat -tulpn | grep :5001

# 查看最近访问日志（云端）
tail -n 200 /var/log/tutorial_center_fixed.log
```





