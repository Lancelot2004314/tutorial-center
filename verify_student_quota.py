#!/usr/bin/env python3
"""
验证学生课时计算是否正确
检查数据库中的已用课时是否与实际课程消耗匹配
"""

import sys
sys.path.insert(0, "src")
from models import Schedule, Subject, Student
from extensions import db
from app_cloud import create_app

def verify_student_quota():
    app = create_app()
    with app.app_context():
        print("=== 学生课时计算验证 ===")
        
        # 查找有课时记录的学生
        students_with_quota = Student.query.filter(Student.total_quota > 0).all()
        
        print(f"\n找到 {len(students_with_quota)} 个有课时额度的学生:")
        
        inconsistent_students = []
        
        for student in students_with_quota:
            print(f"\n学生: {student.name}")
            print(f"  总额度: {student.total_quota}课时")
            print(f"  已用额度: {student.used_quota}课时") 
            print(f"  剩余额度: {student.remaining_quota}课时")
            
            # 查找该学生的所有课程记录
            schedules = Schedule.query.filter_by(student_id=student.id).order_by(Schedule.created_at.desc()).all()
            print(f"  总课程记录数: {len(schedules)}")
            
            total_calculated = 0.0
            print(f"  最近课程记录:")
            
            for i, schedule in enumerate(schedules[:5], 1):  # 只显示最近5次
                if schedule.subject:
                    consumption = schedule.calculate_quota_consumption()
                    date_str = schedule.created_at.strftime('%m-%d %H:%M')
                    print(f"    {i}. {date_str} - {schedule.subject.name}: {consumption}课时")
                else:
                    date_str = schedule.created_at.strftime('%m-%d %H:%M')
                    print(f"    {i}. {date_str} - 无科目信息")
            
            # 计算所有课程的总消耗
            for schedule in schedules:
                if schedule.subject:
                    consumption = schedule.calculate_quota_consumption()
                    total_calculated += consumption
            
            print(f"  实际计算总消耗: {total_calculated:.2f}课时")
            print(f"  数据库中已用: {float(student.used_quota or 0):.2f}课时")
            
            difference = abs(float(student.used_quota or 0) - total_calculated)
            if difference > 0.01:
                print(f"  ⚠️  数据不一致！差异: {difference:.2f}课时")
                inconsistent_students.append({
                    'name': student.name,
                    'id': student.id,
                    'database_used': float(student.used_quota or 0),
                    'calculated_used': total_calculated,
                    'difference': difference
                })
            else:
                print(f"  ✅ 数据一致")
        
        # 总结报告
        print(f"\n=== 验证总结 ===")
        if inconsistent_students:
            print(f"发现 {len(inconsistent_students)} 个学生的课时数据不一致:")
            for student_info in inconsistent_students:
                print(f"  - {student_info['name']}: 数据库显示{student_info['database_used']:.2f}, 实际应为{student_info['calculated_used']:.2f}")
                
            print(f"\n建议检查课时扣减逻辑或手动修正数据")
        else:
            print("✅ 所有学生的课时数据都是一致的！")
        
        # 检查最近的课程添加情况
        print(f"\n=== 最近课程添加情况 ===")
        recent_schedules = Schedule.query.order_by(Schedule.created_at.desc()).limit(10).all()
        for i, schedule in enumerate(recent_schedules, 1):
            if schedule.student and schedule.subject:
                date_str = schedule.created_at.strftime('%m-%d %H:%M')
                consumption = schedule.calculate_quota_consumption()
                print(f"{i}. {date_str} - {schedule.student.name} - {schedule.subject.name}: {consumption}课时")

if __name__ == "__main__":
    verify_student_quota()
