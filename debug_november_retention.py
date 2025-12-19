#!/usr/bin/env python3
"""
调试脚本：展示2025年11月留存率的详细计算逻辑
"""
import sys
import os
from datetime import datetime, timedelta
from sqlalchemy import and_

# 添加路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from app_cloud import create_app
from extensions import db
from models import Schedule, Student, Teacher, Subject

app = create_app()

def get_month_range(year, month):
    """获取指定月份的起止日期"""
    start_date = datetime(year, month, 1)
    if month == 12:
        end_date = datetime(year + 1, 1, 1) - timedelta(seconds=1)
    else:
        end_date = datetime(year, month + 1, 1) - timedelta(seconds=1)
    return start_date, end_date

def debug_november_2025():
    """调试2025年11月的留存率计算"""
    with app.app_context():
        print("=" * 80)
        print("🔍 2025年11月留存率计算详细分析")
        print("=" * 80)
        print()
        
        # 时间范围
        year, month = 2025, 11
        current_start, current_end = get_month_range(year, month)
        prev_start, prev_end = get_month_range(year, month - 1)
        
        print(f"📅 时间范围:")
        print(f"   上月(10月): {prev_start.strftime('%Y-%m-%d')} 至 {prev_end.strftime('%Y-%m-%d')}")
        print(f"   本月(11月): {current_start.strftime('%Y-%m-%d')} 至 {current_end.strftime('%Y-%m-%d')}")
        print(f"   今天日期: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print()
        
        # 检查10月的课程
        print("=" * 80)
        print("📊 第一步：查询10月的课程（上月）")
        print("=" * 80)
        
        prev_schedules = Schedule.query.filter(
            and_(
                Schedule.start_time >= prev_start,
                Schedule.start_time <= prev_end,
                Schedule.start_time <= datetime.now(),
                Schedule.student_id.isnot(None)
            )
        ).all()
        
        print(f"✅ 找到 {len(prev_schedules)} 节10月的课程")
        
        # 统计10月的学生-科目组合
        prev_student_subject = set()
        prev_details = {}
        
        for schedule in prev_schedules:
            key = (schedule.student_id, schedule.subject_id)
            prev_student_subject.add(key)
            
            if key not in prev_details:
                student = Student.query.get(schedule.student_id)
                subject = Subject.query.get(schedule.subject_id)
                teacher = Teacher.query.get(schedule.teacher_id)
                prev_details[key] = {
                    'student_name': student.name if student else 'Unknown',
                    'subject_name': subject.name if subject else 'Unknown',
                    'teacher_name': teacher.name if teacher else 'Unknown',
                    'schedules': []
                }
            prev_details[key]['schedules'].append({
                'time': schedule.start_time.strftime('%Y-%m-%d %H:%M'),
                'teacher': Teacher.query.get(schedule.teacher_id).name if schedule.teacher_id else 'Unknown'
            })
        
        print(f"✅ 10月有 {len(prev_student_subject)} 个学生-科目组合\n")
        
        print("详细列表 (前20个):")
        for i, (key, detail) in enumerate(list(prev_details.items())[:20]):
            student_id, subject_id = key
            print(f"  {i+1}. 学生: {detail['student_name']} | 科目: {detail['subject_name']} | 教师: {detail['teacher_name']}")
            print(f"      课程数: {len(detail['schedules'])}节")
            for sched in detail['schedules'][:3]:
                print(f"        - {sched['time']}")
            if len(detail['schedules']) > 3:
                print(f"        ... 还有{len(detail['schedules']) - 3}节")
        
        if len(prev_details) > 20:
            print(f"  ... 还有 {len(prev_details) - 20} 个组合")
        print()
        
        # 检查11月的课程
        print("=" * 80)
        print("📊 第二步：查询11月的课程（本月）")
        print("=" * 80)
        
        current_schedules = Schedule.query.filter(
            and_(
                Schedule.start_time >= current_start,
                Schedule.start_time <= current_end,
                Schedule.start_time <= datetime.now(),  # ⚠️ 关键过滤条件
                Schedule.student_id.isnot(None)
            )
        ).all()
        
        print(f"✅ 找到 {len(current_schedules)} 节11月的课程")
        print(f"⚠️  注意：只统计已发生的课程（<= 今天）")
        print()
        
        # 统计11月的学生-科目组合
        current_student_subject = set()
        current_details = {}
        
        for schedule in current_schedules:
            key = (schedule.student_id, schedule.subject_id)
            current_student_subject.add(key)
            
            if key not in current_details:
                student = Student.query.get(schedule.student_id)
                subject = Subject.query.get(schedule.subject_id)
                teacher = Teacher.query.get(schedule.teacher_id)
                current_details[key] = {
                    'student_name': student.name if student else 'Unknown',
                    'subject_name': subject.name if subject else 'Unknown',
                    'teacher_name': teacher.name if teacher else 'Unknown',
                    'schedules': []
                }
            current_details[key]['schedules'].append({
                'time': schedule.start_time.strftime('%Y-%m-%d %H:%M'),
                'teacher': Teacher.query.get(schedule.teacher_id).name if schedule.teacher_id else 'Unknown'
            })
        
        print(f"✅ 11月有 {len(current_student_subject)} 个学生-科目组合\n")
        
        print("详细列表 (前20个):")
        for i, (key, detail) in enumerate(list(current_details.items())[:20]):
            student_id, subject_id = key
            print(f"  {i+1}. 学生: {detail['student_name']} | 科目: {detail['subject_name']} | 教师: {detail['teacher_name']}")
            print(f"      课程数: {len(detail['schedules'])}节")
            for sched in detail['schedules'][:3]:
                print(f"        - {sched['time']}")
            if len(detail['schedules']) > 3:
                print(f"        ... 还有{len(detail['schedules']) - 3}节")
        
        if len(current_details) > 20:
            print(f"  ... 还有 {len(current_details) - 20} 个组合")
        print()
        
        # 计算留存和流失
        print("=" * 80)
        print("📊 第三步：计算留存和流失")
        print("=" * 80)
        
        retained = prev_student_subject & current_student_subject
        lost = prev_student_subject - current_student_subject
        new = current_student_subject - prev_student_subject
        
        retention_rate = (len(retained) / len(prev_student_subject) * 100) if prev_student_subject else 0
        
        print(f"✅ 续报数量: {len(retained)} 个学生-科目组合")
        print(f"❌ 流失数量: {len(lost)} 个学生-科目组合")
        print(f"🆕 新增数量: {len(new)} 个学生-科目组合")
        print(f"📈 续报率: {retention_rate:.2f}%")
        print()
        
        # 显示流失的学生
        if lost:
            print("❌ 流失的学生-科目组合:")
            lost_student_names = set()
            for i, key in enumerate(lost):
                if key in prev_details:
                    detail = prev_details[key]
                    print(f"  {i+1}. 学生: {detail['student_name']} | 科目: {detail['subject_name']} | 教师: {detail['teacher_name']}")
                    lost_student_names.add(detail['student_name'])
            print()
            print(f"📋 去重后流失的学生名单 ({len(lost_student_names)} 人):")
            for name in sorted(lost_student_names):
                print(f"  - {name}")
        print()
        
        # 检查未来课程
        print("=" * 80)
        print("⚠️  第四步：检查11月未来的课程（未计入统计）")
        print("=" * 80)
        
        future_schedules = Schedule.query.filter(
            and_(
                Schedule.start_time >= current_start,
                Schedule.start_time <= current_end,
                Schedule.start_time > datetime.now(),  # 未来的课程
                Schedule.student_id.isnot(None)
            )
        ).all()
        
        print(f"🔮 找到 {len(future_schedules)} 节11月未来的课程（未计入统计）")
        
        if future_schedules:
            future_student_subject = set()
            for schedule in future_schedules:
                key = (schedule.student_id, schedule.subject_id)
                future_student_subject.add(key)
            
            print(f"🔮 涉及 {len(future_student_subject)} 个学生-科目组合")
            print()
            print("详细列表 (前10个):")
            for i, schedule in enumerate(future_schedules[:10]):
                student = Student.query.get(schedule.student_id)
                subject = Subject.query.get(schedule.subject_id)
                teacher = Teacher.query.get(schedule.teacher_id)
                print(f"  {i+1}. {schedule.start_time.strftime('%Y-%m-%d %H:%M')} | "
                      f"学生: {student.name if student else 'Unknown'} | "
                      f"科目: {subject.name if subject else 'Unknown'} | "
                      f"教师: {teacher.name if teacher else 'Unknown'}")
            
            if len(future_schedules) > 10:
                print(f"  ... 还有 {len(future_schedules) - 10} 节课")
        
        print()
        print("=" * 80)
        print("💡 关键发现:")
        print("=" * 80)
        print(f"1. 统计单位是【学生-科目组合】，不是单纯的学生人数")
        print(f"2. 只统计【已发生的课程】（<= 今天），未来课程不计入")
        print(f"3. 如果今天是11月1日，那么11月可能只有很少的已发生课程")
        print(f"4. 这可能导致续报率看起来很低，因为本月数据不完整")
        print()

if __name__ == '__main__':
    debug_november_2025()

