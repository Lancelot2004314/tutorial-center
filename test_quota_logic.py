#!/usr/bin/env python3
"""
课时计算逻辑测试脚本
用于验证阿里云服务器上的课时计算是否正常工作
"""

import sys
from datetime import datetime, timedelta
sys.path.insert(0, "src")
from models import Schedule, Subject, Student
from extensions import db
from app_cloud import create_app

def test_quota_logic():
    app = create_app()
    with app.app_context():
        print("=== 课时计算详细测试 ===")
        
        # 获取一个科目进行测试
        subject = Subject.query.filter_by(name="小学数学").first()
        if subject:
            print(f"\n测试科目: {subject.name}")
            print(f"年级等级: {subject.grade_level}")
            print(f"标准课时长度: {subject.get_lesson_duration_hours()}小时/课时")
            
            # 测试不同时长的课时消耗
            test_durations = [0.5, 1.0, 1.5, 2.0, 3.0]
            print("\n不同时长的课时消耗:")
            for duration in test_durations:
                consumption = subject.calculate_quota_consumption(duration)
                print(f"   {duration}小时 -> {consumption}课时")
        
        # 测试实际的Schedule计算
        print("\n=== 实际课程计算测试 ===")
        
        # 创建测试时间
        start_time = datetime(2025, 9, 14, 7, 0)  # 07:00
        end_time = datetime(2025, 9, 14, 7, 30)   # 07:30
        
        print(f"测试时间段: {start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')}")
        
        # 测试Schedule对象计算
        with db.session.no_autoflush:
            test_schedule = Schedule(
                start_time=start_time,
                end_time=end_time,
                subject_id=subject.id if subject else 1
            )
            test_schedule.subject = subject
            
            duration = test_schedule.duration_hours
            consumption = test_schedule.calculate_quota_consumption()
            
            print(f"课程时长: {duration}小时")
            print(f"计算消耗: {consumption}课时")
            print(f"显示格式: {test_schedule.quota_consumption_display}")
            
        # 确保临时对象不在会话中
        if test_schedule in db.session:
            db.session.expunge(test_schedule)
        
        # 检查学生课时验证
        print("\n=== 学生课时验证测试 ===")
        # remaining_quota是property，需要查找有总额度的学生
        student = Student.query.filter(Student.total_quota > 0).first()
        if student:
            print(f"测试学生: {student.name}")
            print(f"剩余课时: {student.remaining_quota}")
            
            can_schedule = student.can_schedule_lesson(consumption)
            print(f"是否可以安排 {consumption}课时的课程: {can_schedule}")
            
            # 测试边界情况
            exact_quota = student.remaining_quota
            print(f"是否可以安排 {exact_quota}课时的课程: {student.can_schedule_lesson(exact_quota)}")
            print(f"是否可以安排 {exact_quota + 0.1}课时的课程: {student.can_schedule_lesson(exact_quota + 0.1)}")
        
        # 测试所有科目的课时计算
        print("\n=== 所有科目课时标准 ===")
        all_subjects = Subject.query.all()
        for subj in all_subjects:
            duration = subj.get_lesson_duration_hours()
            # 测试30分钟课程的消耗
            consumption_30min = subj.calculate_quota_consumption(0.5)
            print(f"{subj.name}: {duration}小时/课时, 30分钟课程消耗{consumption_30min}课时")
        
        # 检查最近的实际课程记录
        print("\n=== 最近课程记录验证 ===")
        recent_schedules = Schedule.query.order_by(Schedule.created_at.desc()).limit(5).all()
        for i, schedule in enumerate(recent_schedules, 1):
            if schedule.subject and schedule.student:
                duration = schedule.duration_hours
                consumption = schedule.calculate_quota_consumption()
                print(f"{i}. 学生: {schedule.student.name}, 科目: {schedule.subject.name}")
                print(f"   时长: {duration}小时, 消耗: {consumption}课时, 创建时间: {schedule.created_at}")
            else:
                print(f"{i}. 课程ID {schedule.id}: 数据不完整")

if __name__ == "__main__":
    test_quota_logic()
