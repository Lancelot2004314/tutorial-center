#!/usr/bin/env python3
"""
修复学生课时计算问题
分析并修正不一致的课时数据
"""

import sys
sys.path.insert(0, "src")
from models import Schedule, Subject, Student
from extensions import db
from app_cloud import create_app

def analyze_and_fix_quota():
    app = create_app()
    with app.app_context():
        print("=== 课时问题分析与修复 ===")
        
        # 查找有问题的学生
        problem_students = []
        students_with_quota = Student.query.filter(Student.total_quota > 0).all()
        
        for student in students_with_quota:
            schedules = Schedule.query.filter_by(student_id=student.id).all()
            
            # 计算实际应该消耗的课时
            actual_consumption = 0.0
            for schedule in schedules:
                if schedule.subject:
                    consumption = schedule.calculate_quota_consumption()
                    actual_consumption += consumption
            
            database_used = float(student.used_quota or 0)
            difference = abs(database_used - actual_consumption)
            
            if difference > 0.01:  # 有差异
                problem_students.append({
                    'student': student,
                    'actual_should_be': actual_consumption,
                    'database_shows': database_used,
                    'difference': difference,
                    'schedule_count': len(schedules)
                })
        
        print(f"\n发现 {len(problem_students)} 个学生的课时数据有问题:")
        
        for info in problem_students:
            student = info['student']
            print(f"\n学生: {student.name}")
            print(f"  课程数量: {info['schedule_count']}")
            print(f"  实际应消耗: {info['actual_should_be']:.2f}课时")
            print(f"  数据库显示: {info['database_shows']:.2f}课时")
            print(f"  差异: {info['difference']:.2f}课时")
            
            # 分析可能的原因
            if abs(info['database_shows'] - info['schedule_count']) < 0.1:
                print(f"  🔍 可能原因: 按整数1课时扣减 ({info['schedule_count']}课程 × 1课时 = {info['schedule_count']})")
            elif info['database_shows'] > info['actual_should_be']:
                print(f"  🔍 可能原因: 重复扣减或按错误标准扣减")
            
            # 详细课程记录
            schedules = Schedule.query.filter_by(student_id=student.id).order_by(Schedule.created_at.asc()).all()
            print(f"  课程详细:")
            cumulative = 0.0
            for i, schedule in enumerate(schedules[:5], 1):  # 只显示前5个
                if schedule.subject:
                    consumption = schedule.calculate_quota_consumption()
                    cumulative += consumption
                    date_str = schedule.created_at.strftime('%m-%d %H:%M')
                    print(f"    {i}. {date_str} - {schedule.subject.name}: {consumption}课时 (累计: {cumulative:.2f})")
            
            if len(schedules) > 5:
                print(f"    ... 还有 {len(schedules) - 5} 个课程")
        
        # 询问是否要修复
        if problem_students:
            print(f"\n=== 修复建议 ===")
            print("发现的问题类型:")
            print("1. 系统可能在某些情况下按1课时整数扣减，而不是按实际计算的小数课时")
            print("2. 可能存在重复扣减的情况")
            
            print(f"\n是否要自动修复这些问题? (输入 'yes' 确认)")
            # 注意：在脚本中我们不会等待输入，而是先分析问题
            
            print(f"\n=== 建议修复方案 ===")
            for info in problem_students:
                student = info['student']
                correct_used = info['actual_should_be']
                print(f"\n学生 {student.name}:")
                print(f"  当前已用额度: {info['database_shows']:.2f}课时")
                print(f"  应该的已用额度: {correct_used:.2f}课时")
                print(f"  建议修正: student.used_quota = {correct_used:.2f}")
                print(f"  修正后剩余额度: {float(student.total_quota) - correct_used:.2f}课时")

if __name__ == "__main__":
    analyze_and_fix_quota()
