# 如何启动辅导中心管理系统

## 快速启动

1. **方法一：使用启动脚本**
   ```bash
   ./start_server.sh
   ```

2. **方法二：手动启动**
   ```bash
   export SECRET_KEY="dev-secret-key-for-testing"
   export FLASK_ENV="development"
   cd src && python app.py
   ```

## 系统默认配置

- **访问地址**: http://localhost:5001
- **开发环境**: 
  - 登录功能已禁用（LOGIN_DISABLED = True）
  - CSRF保护已禁用
  - 所有页面可直接访问，无需登录

## 功能状态

✅ **正常工作的功能**：
- 教师管理（添加、编辑、删除、查看课程表）
- 学生管理（添加、编辑、删除、查看课程表）
- 教室管理（添加、编辑、删除、查看使用情况）
- 课程安排（创建、编辑、删除、冲突检测）
- 周调度器（自动生成重复课程）
- 课程分析（统计和报表）
- API接口（批量管理、分析、优化）

## 注意事项

1. 系统会自动处理数据关联问题，即使某些记录缺少关联数据也不会崩溃
2. 数据库文件位于 `src/instance/tutorial_center.db`
3. 如需启用登录功能，请修改 `src/config.py` 中的 `LOGIN_DISABLED = False` 