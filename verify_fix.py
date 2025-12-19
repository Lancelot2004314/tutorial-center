#!/usr/bin/env python3
"""验证修复效果"""
import sys
import os
from datetime import datetime, timedelta
from sqlalchemy import and_

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from app_cloud import create_app
from extensions import db
from models import Schedule, Student, Teacher, Subject

app = create_app()

def get_month_range(year, month):
    start_date = datetime(year, month, 1)
    if month == 12:
        end_date = datetime(year + 1, 1, 1) - timedelta(seconds=1)
    else:
        end_date = datetime(year, month + 1, 1) - timedelta(seconds=1)
    return start_date, end_date

with app.app_context():
    print("=" * 80)
    print("✅ 验证修复效果 - 2025年11月")
    print("=" * 80)
    
    year, month = 2025, 11
    current_start, current_end = get_month_range(year, month)
    
    # 旧方法：只统计已发生的课程
    old_schedules = Schedule.query.filter(
        and_(
            Schedule.start_time >= current_start,
            Schedule.start_time <= current_end,
            Schedule.start_time <= datetime.now(),
            Schedule.student_id.isnot(None)
        )
    ).all()
    
    old_combinations = set()
    for s in old_schedules:
        old_combinations.add((s.student_id, s.subject_id))
    
    # 新方法：包含所有已排课的课程
    new_schedules = Schedule.query.filter(
        and_(
            Schedule.start_time >= current_start,
            Schedule.start_time <= current_end,
            Schedule.student_id.isnot(None)
        )
    ).all()
    
    new_combinations = set()
    for s in new_schedules:
        new_combinations.add((s.student_id, s.subject_id))
    
    print(f"\n📊 11月课程统计（当前时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}）")
    print(f"\n旧方法（只统计已发生）:")
    print(f"  - 课程数：{len(old_schedules)}")
    print(f"  - 学生-科目组合：{len(old_combinations)}")
    
    print(f"\n新方法（包含未来课程）:")
    print(f"  - 课程数：{len(new_schedules)}")
    print(f"  - 学生-科目组合：{len(new_combinations)}")
    
    print(f"\n✅ 改进效果:")
    print(f"  - 增加了 {len(new_schedules) - len(old_schedules)} 节课程")
    print(f"  - 增加了 {len(new_combinations) - len(old_combinations)} 个学生-科目组合")
    
    improvement = ((len(new_combinations) - len(old_combinations)) / len(old_combinations) * 100) if old_combinations else 0
    print(f"  - 提升幅度：{improvement:.1f}%")
    
    print("\n" + "=" * 80)

