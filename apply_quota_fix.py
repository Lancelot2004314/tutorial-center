#!/usr/bin/env python3
"""
自动修复学生课时数据不一致问题
"""

import sys
sys.path.insert(0, "src")
from models import Schedule, Subject, Student
from extensions import db
from app_cloud import create_app

def apply_quota_fix():
    app = create_app()
    with app.app_context():
        print("=== 自动修复学生课时数据 ===")
        
        # 要修复的学生
        students_to_fix = [
            {"name": "小明", "correct_used": 6.96},
            {"name": "卓恩", "correct_used": 0.66}, 
            {"name": "Daisy", "correct_used": 0.66}
        ]
        
        fixed_count = 0
        
        for student_info in students_to_fix:
            student = Student.query.filter_by(name=student_info["name"]).first()
            if student:
                old_used = float(student.used_quota or 0)
                new_used = student_info["correct_used"]
                old_remaining = student.remaining_quota
                
                print(f"\n修复学生: {student.name}")
                print(f"  修复前: 已用{old_used:.2f}课时, 剩余{old_remaining:.2f}课时")
                
                # 更新已用课时
                student.used_quota = round(new_used, 2)
                
                new_remaining = student.remaining_quota
                print(f"  修复后: 已用{new_used:.2f}课时, 剩余{new_remaining:.2f}课时")
                print(f"  变化: 已用课时 {old_used:.2f} -> {new_used:.2f} (差异: {old_used - new_used:.2f})")
                print(f"         剩余课时 {old_remaining:.2f} -> {new_remaining:.2f} (增加: {new_remaining - old_remaining:.2f})")
                
                fixed_count += 1
            else:
                print(f"⚠️ 未找到学生: {student_info['name']}")
        
        if fixed_count > 0:
            try:
                db.session.commit()
                print(f"\n✅ 成功修复 {fixed_count} 个学生的课时数据！")
                
                # 验证修复结果
                print(f"\n=== 修复验证 ===")
                for student_info in students_to_fix:
                    student = Student.query.filter_by(name=student_info["name"]).first()
                    if student:
                        # 重新计算实际消耗
                        schedules = Schedule.query.filter_by(student_id=student.id).all()
                        actual_consumption = 0.0
                        for schedule in schedules:
                            if schedule.subject:
                                consumption = schedule.calculate_quota_consumption()
                                actual_consumption += consumption
                        
                        database_used = float(student.used_quota or 0)
                        print(f"  {student.name}: 数据库{database_used:.2f}课时 vs 实际{actual_consumption:.2f}课时 - {'✅一致' if abs(database_used - actual_consumption) < 0.01 else '❌不一致'}")
                
            except Exception as e:
                db.session.rollback()
                print(f"❌ 修复失败: {str(e)}")
        else:
            print("没有需要修复的学生数据")

if __name__ == "__main__":
    apply_quota_fix()
