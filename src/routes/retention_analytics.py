"""
学生续报率统计分析路由
"""
from flask import Blueprint, render_template, request, jsonify, send_file
from sqlalchemy import func, extract, and_, distinct
from datetime import datetime, timedelta
from collections import defaultdict
import calendar
import io

from models.schedule import Schedule
from models.student import Student
from models.teacher import Teacher
from models.subject import Subject
from extensions import db

retention_analytics_bp = Blueprint('retention_analytics', __name__, url_prefix='/retention-analytics')

@retention_analytics_bp.route('/')
def analytics_page():
    """续报率分析主页面"""
    try:
        return render_template('retention_analytics.html')
    except Exception as e:
        return render_template('error.html', error=f'加载页面失败: {str(e)}')

@retention_analytics_bp.route('/api/overall-retention')
def api_overall_retention():
    """获取整体续报率数据"""
    try:
        # 获取所有历史月份数据
        retention_data = calculate_monthly_retention_overall()
        
        return jsonify({
            'success': True,
            'retention_data': retention_data
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@retention_analytics_bp.route('/api/teacher-retention')
def api_teacher_retention():
    """获取按教师统计的续报率数据"""
    try:
        month = request.args.get('month')
        
        if month:
            # 获取指定月份的教师续报率
            retention_data = calculate_teacher_retention_for_month(month)
        else:
            # 获取当前月份的教师续报率
            now = datetime.now()
            month_str = now.strftime('%Y-%m')
            retention_data = calculate_teacher_retention_for_month(month_str)
        
        return jsonify({
            'success': True,
            'teacher_retention': retention_data
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@retention_analytics_bp.route('/api/subject-retention')
def api_subject_retention():
    """获取按科目统计的续报率数据"""
    try:
        month = request.args.get('month')
        
        if month:
            retention_data = calculate_subject_retention_for_month(month)
        else:
            now = datetime.now()
            month_str = now.strftime('%Y-%m')
            retention_data = calculate_subject_retention_for_month(month_str)
        
        return jsonify({
            'success': True,
            'subject_retention': retention_data
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@retention_analytics_bp.route('/api/export-excel')
def api_export_excel():
    """导出Excel报表"""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        
        wb = Workbook()
        
        # Sheet 1: 整体续报率趋势
        ws1 = wb.active
        ws1.title = "整体续报率趋势"
        
        # 设置表头样式
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        
        ws1.append(['月份', '上月学生数', '本月学生数', '续报人数', '续报率(%)', '流失人数'])
        for cell in ws1[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
        
        retention_data = calculate_monthly_retention_overall()
        for data in retention_data:
            ws1.append([
                data['month'],
                data['prev_month_students'],
                data['current_month_students'],
                data['retained_students'],
                round(data['retention_rate'], 2),
                data['lost_students']
            ])
        
        # Sheet 2: 按教师统计
        ws2 = wb.create_sheet("按教师统计")
        ws2.append(['教师姓名', '上月学生数', '本月学生数', '续报人数', '续报率(%)', '流失学生'])
        for cell in ws2[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
        
        now = datetime.now()
        month_str = now.strftime('%Y-%m')
        teacher_data = calculate_teacher_retention_for_month(month_str)
        for data in teacher_data:
            ws2.append([
                data['teacher_name'],
                data['prev_month_students'],
                data['current_month_students'],
                data['retained_students'],
                round(data['retention_rate'], 2),
                ', '.join(data['lost_student_names'])
            ])
        
        # Sheet 3: 按科目统计
        ws3 = wb.create_sheet("按科目统计")
        ws3.append(['科目名称', '上月学生数', '本月学生数', '续报人数', '续报率(%)'])
        for cell in ws3[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
        
        subject_data = calculate_subject_retention_for_month(month_str)
        for data in subject_data:
            ws3.append([
                data['subject_name'],
                data['prev_month_students'],
                data['current_month_students'],
                data['retained_students'],
                round(data['retention_rate'], 2)
            ])
        
        # 调整列宽
        for ws in [ws1, ws2, ws3]:
            for column in ws.columns:
                max_length = 0
                column = list(column)
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                ws.column_dimensions[column[0].column_letter].width = adjusted_width
        
        # 保存到内存
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        filename = f'续报率统计_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        
        return send_file(
            output,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

# 辅助函数

def get_month_range(year, month):
    """获取指定月份的起止日期"""
    start_date = datetime(year, month, 1)
    if month == 12:
        end_date = datetime(year + 1, 1, 1) - timedelta(seconds=1)
    else:
        end_date = datetime(year, month + 1, 1) - timedelta(seconds=1)
    return start_date, end_date

def calculate_monthly_retention_overall():
    """计算所有历史月份的整体续报率"""
    # 获取最早的课程时间
    first_schedule = Schedule.query.order_by(Schedule.start_time.asc()).first()
    if not first_schedule:
        return []
    
    start_date = first_schedule.start_time
    current_date = datetime.now()
    
    retention_data = []
    
    # 从第二个月开始计算（第一个月没有上月数据）
    year = start_date.year
    month = start_date.month + 1
    if month > 12:
        month = 1
        year += 1
    
    while year < current_date.year or (year == current_date.year and month <= current_date.month):
        # 当前月时间范围
        current_start, current_end = get_month_range(year, month)
        
        # 上月时间范围
        if month == 1:
            prev_year = year - 1
            prev_month = 12
        else:
            prev_year = year
            prev_month = month - 1
        prev_start, prev_end = get_month_range(prev_year, prev_month)
        
        # 上月学生-科目组合（只统计已发生的课程）
        prev_students = db.session.query(
            Schedule.student_id,
            Schedule.subject_id
        ).filter(
            and_(
                Schedule.start_time >= prev_start,
                Schedule.start_time <= prev_end,
                Schedule.start_time <= datetime.now(),
                Schedule.student_id.isnot(None)
            )
        ).distinct().all()
        
        # 本月学生-科目组合（包含未来已排课的课程）
        current_students = db.session.query(
            Schedule.student_id,
            Schedule.subject_id
        ).filter(
            and_(
                Schedule.start_time >= current_start,
                Schedule.start_time <= current_end,
                Schedule.student_id.isnot(None)
            )
        ).distinct().all()
        
        prev_set = set((s.student_id, s.subject_id) for s in prev_students)
        current_set = set((s.student_id, s.subject_id) for s in current_students)
        
        retained = prev_set & current_set
        lost = prev_set - current_set
        
        retention_rate = (len(retained) / len(prev_set) * 100) if prev_set else 0
        
        retention_data.append({
            'month': f'{year}年{month}月',
            'year': year,
            'month_num': month,
            'prev_month_students': len(prev_set),
            'current_month_students': len(current_set),
            'retained_students': len(retained),
            'lost_students': len(lost),
            'retention_rate': retention_rate
        })
        
        # 下一个月
        month += 1
        if month > 12:
            month = 1
            year += 1
    
    return retention_data

def calculate_teacher_retention_for_month(month_str):
    """计算指定月份各教师的续报率"""
    try:
        year, month = map(int, month_str.split('-'))
    except:
        return []
    
    # 当前月时间范围
    current_start, current_end = get_month_range(year, month)
    
    # 上月时间范围
    if month == 1:
        prev_year = year - 1
        prev_month = 12
    else:
        prev_year = year
        prev_month = month - 1
    prev_start, prev_end = get_month_range(prev_year, prev_month)
    
    # 获取所有教师
    teachers = Teacher.query.all()
    teacher_retention_data = []
    
    for teacher in teachers:
        # 上月该教师的学生-科目组合
        prev_students = db.session.query(
            Schedule.student_id,
            Schedule.subject_id,
            Student.name
        ).join(
            Student, Schedule.student_id == Student.id
        ).filter(
            and_(
                Schedule.teacher_id == teacher.id,
                Schedule.start_time >= prev_start,
                Schedule.start_time <= prev_end,
                Schedule.start_time <= datetime.now(),
                Schedule.student_id.isnot(None)
            )
        ).distinct().all()
        
        # 本月该教师的学生-科目组合（包含未来已排课的课程）
        current_students = db.session.query(
            Schedule.student_id,
            Schedule.subject_id
        ).filter(
            and_(
                Schedule.teacher_id == teacher.id,
                Schedule.start_time >= current_start,
                Schedule.start_time <= current_end,
                Schedule.student_id.isnot(None)
            )
        ).distinct().all()
        
        if not prev_students:
            continue  # 上月没有学生，跳过
        
        prev_dict = {(s.student_id, s.subject_id): s.name for s in prev_students}
        prev_set = set(prev_dict.keys())
        current_set = set((s.student_id, s.subject_id) for s in current_students)
        
        retained = prev_set & current_set
        lost = prev_set - current_set
        
        # 去重：一个学生只显示一次，即使流失了多个科目
        lost_student_names = list(set([prev_dict[key] for key in lost]))
        
        retention_rate = (len(retained) / len(prev_set) * 100) if prev_set else 0
        
        teacher_retention_data.append({
            'teacher_id': teacher.id,
            'teacher_name': teacher.name,
            'prev_month_students': len(prev_set),
            'current_month_students': len(current_set),
            'retained_students': len(retained),
            'lost_students': len(lost),
            'lost_student_names': lost_student_names,
            'retention_rate': retention_rate
        })
    
    # 按续报率排序
    teacher_retention_data.sort(key=lambda x: x['retention_rate'], reverse=True)
    
    return teacher_retention_data

def calculate_subject_retention_for_month(month_str):
    """计算指定月份各科目的续报率"""
    try:
        year, month = map(int, month_str.split('-'))
    except:
        return []
    
    # 当前月时间范围
    current_start, current_end = get_month_range(year, month)
    
    # 上月时间范围
    if month == 1:
        prev_year = year - 1
        prev_month = 12
    else:
        prev_year = year
        prev_month = month - 1
    prev_start, prev_end = get_month_range(prev_year, prev_month)
    
    # 获取所有科目
    subjects = Subject.query.all()
    subject_retention_data = []
    
    for subject in subjects:
        # 上月该科目的学生
        prev_students = db.session.query(
            Schedule.student_id
        ).filter(
            and_(
                Schedule.subject_id == subject.id,
                Schedule.start_time >= prev_start,
                Schedule.start_time <= prev_end,
                Schedule.start_time <= datetime.now(),
                Schedule.student_id.isnot(None)
            )
        ).distinct().all()
        
        # 本月该科目的学生（包含未来已排课的课程）
        current_students = db.session.query(
            Schedule.student_id
        ).filter(
            and_(
                Schedule.subject_id == subject.id,
                Schedule.start_time >= current_start,
                Schedule.start_time <= current_end,
                Schedule.student_id.isnot(None)
            )
        ).distinct().all()
        
        if not prev_students:
            continue
        
        prev_set = set(s.student_id for s in prev_students)
        current_set = set(s.student_id for s in current_students)
        
        retained = prev_set & current_set
        lost = prev_set - current_set
        
        retention_rate = (len(retained) / len(prev_set) * 100) if prev_set else 0
        
        subject_retention_data.append({
            'subject_id': subject.id,
            'subject_name': subject.name,
            'prev_month_students': len(prev_set),
            'current_month_students': len(current_set),
            'retained_students': len(retained),
            'lost_students': len(lost),
            'retention_rate': retention_rate
        })
    
    # 按续报率排序
    subject_retention_data.sort(key=lambda x: x['retention_rate'], reverse=True)
    
    return subject_retention_data

