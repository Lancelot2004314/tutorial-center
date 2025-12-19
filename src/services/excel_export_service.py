# -*- coding: utf-8 -*-
"""
教师课表Excel导出服务
提供教师课表的Excel格式导出功能
"""

import pandas as pd
from datetime import datetime, timedelta
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
from io import BytesIO
import logging

logger = logging.getLogger(__name__)

class TeacherScheduleExcelExporter:
    """教师课表Excel导出器"""
    
    def __init__(self):
        self.time_slots = self._generate_time_slots()
        self.weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
        
    def _generate_time_slots(self):
        """生成时间段列表"""
        time_slots = []
        start_hour = 7
        end_hour = 21
        
        current_time = datetime.strptime(f'{start_hour}:00', '%H:%M')
        end_time = datetime.strptime(f'{end_hour}:00', '%H:%M')
        
        while current_time < end_time:
            slot_end = current_time + timedelta(minutes=30)
            time_slots.append({
                'start': current_time.time(),
                'end': slot_end.time(),
                'display': f"{current_time.strftime('%H:%M')}-{slot_end.strftime('%H:%M')}"
            })
            current_time = slot_end
            
        return time_slots
    
    def export_teacher_schedule(self, teacher, schedules, start_of_week):
        """
        导出教师课表为Excel文件
        
        Args:
            teacher: Teacher对象
            schedules: 课程安排列表
            start_of_week: 周起始日期
            
        Returns:
            BytesIO对象，包含Excel文件数据
        """
        try:
            # 创建工作簿
            wb = Workbook()
            ws = wb.active
            ws.title = f"{teacher.name}的课表"
            
            # 设置标题
            week_end = start_of_week + timedelta(days=6)
            title = f"{teacher.name}老师课程表"
            subtitle = f"日期: {start_of_week.strftime('%Y年%m月%d日')} - {week_end.strftime('%Y年%m月%d日')}"
            
            # 写入标题
            ws.merge_cells('A1:H1')
            ws['A1'] = title
            ws['A1'].font = Font(size=16, bold=True)
            ws['A1'].alignment = Alignment(horizontal='center')
            
            ws.merge_cells('A2:H2')
            ws['A2'] = subtitle
            ws['A2'].font = Font(size=12)
            ws['A2'].alignment = Alignment(horizontal='center')
            
            # 创建课表数据结构
            schedule_data = self._create_schedule_matrix(schedules, start_of_week)
            
            # 写入表头
            headers = ['时间段'] + self.weekdays
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=4, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')
                cell.alignment = Alignment(horizontal='center')
            
            # 写入课表数据
            for row_idx, time_slot in enumerate(self.time_slots, 5):
                # 时间段列
                time_cell = ws.cell(row=row_idx, column=1, value=time_slot['display'])
                time_cell.font = Font(bold=True)
                time_cell.alignment = Alignment(horizontal='center')
                
                # 各天课程
                for day_idx in range(7):
                    col_idx = day_idx + 2
                    course_info = schedule_data.get((time_slot['start'], day_idx), '')
                    
                    cell = ws.cell(row=row_idx, column=col_idx, value=course_info)
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                    
                    # 如果有课程，设置背景色
                    if course_info:
                        cell.fill = PatternFill(start_color='E6F3FF', end_color='E6F3FF', fill_type='solid')
            
            # 设置列宽
            ws.column_dimensions['A'].width = 15  # 时间段列
            for col in 'BCDEFGH':
                ws.column_dimensions[col].width = 20  # 各天列
            
            # 设置行高
            for row in range(5, len(self.time_slots) + 5):
                ws.row_dimensions[row].height = 40
            
            # 添加边框
            self._add_borders(ws, len(self.time_slots) + 4, 8)
            
            # 添加统计信息
            self._add_statistics(ws, schedules, len(self.time_slots) + 6)
            
            # 保存到BytesIO
            excel_buffer = BytesIO()
            wb.save(excel_buffer)
            excel_buffer.seek(0)
            
            logger.info(f"成功导出{teacher.name}的课表")
            return excel_buffer
            
        except Exception as e:
            logger.error(f"导出教师课表失败: {str(e)}")
            raise
    
    def _create_schedule_matrix(self, schedules, start_of_week):
        """创建课表矩阵数据"""
        schedule_matrix = {}
        
        for schedule in schedules:
            # 计算课程在一周中的天数索引
            day_index = schedule.start_time.weekday()
            
            # 找到对应的时间段
            for time_slot in self.time_slots:
                if (schedule.start_time.time() <= time_slot['start'] and 
                    schedule.end_time.time() > time_slot['start']):
                    
                    # 创建课程信息
                    course_info = self._format_course_info(schedule)
                    schedule_matrix[(time_slot['start'], day_index)] = course_info
        
        return schedule_matrix
    
    def _format_course_info(self, schedule):
        """格式化课程信息"""
        info_parts = []
        
        # 年级+科目
        if hasattr(schedule, 'grade_subject_display'):
            info_parts.append(schedule.grade_subject_display)
        elif schedule.subject:
            info_parts.append(schedule.subject.name)
        
        # 学生信息
        if hasattr(schedule, 'grouped_students') and schedule.grouped_students:
            if len(schedule.grouped_students) == 1:
                info_parts.append(f"学生: {schedule.grouped_students[0].name}")
            else:
                info_parts.append(f"学生: {len(schedule.grouped_students)}名")
        elif schedule.student:
            info_parts.append(f"学生: {schedule.student.name}")
        
        # 教室
        if schedule.classroom:
            info_parts.append(f"教室: {schedule.classroom.name}")
        
        # 时间
        time_info = f"{schedule.start_time.strftime('%H:%M')}-{schedule.end_time.strftime('%H:%M')}"
        info_parts.append(time_info)
        
        return '\n'.join(info_parts)
    
    def _add_borders(self, ws, max_row, max_col):
        """添加表格边框"""
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        for row in range(4, max_row + 1):
            for col in range(1, max_col + 1):
                ws.cell(row=row, column=col).border = thin_border
    
    def _add_statistics(self, ws, schedules, start_row):
        """添加统计信息"""
        stats_row = start_row + 1
        
        # 统计标题
        ws.merge_cells(f'A{stats_row}:H{stats_row}')
        ws[f'A{stats_row}'] = "课程统计"
        ws[f'A{stats_row}'].font = Font(size=14, bold=True)
        ws[f'A{stats_row}'].alignment = Alignment(horizontal='center')
        
        stats_row += 2
        
        # 总课程数
        ws[f'A{stats_row}'] = f"总课程数: {len(schedules)}"
        
        # 按科目统计
        subject_count = {}
        total_hours = 0
        
        for schedule in schedules:
            if schedule.subject:
                subject_name = schedule.grade_subject_display if hasattr(schedule, 'grade_subject_display') else schedule.subject.name
                subject_count[subject_name] = subject_count.get(subject_name, 0) + 1
            
            # 计算总学时
            duration = (schedule.end_time - schedule.start_time).total_seconds() / 3600
            total_hours += duration
        
        stats_row += 1
        ws[f'A{stats_row}'] = f"总学时: {total_hours:.1f}小时"
        
        # 科目分布
        stats_row += 2
        ws[f'A{stats_row}'] = "科目分布:"
        for subject, count in subject_count.items():
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {subject}: {count}节课"


class MasterTimetableExcelExporter:
    """主时间表Excel导出器"""
    
    def __init__(self):
        self.time_slots = self._generate_time_slots()
        self.weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
        
    def _generate_time_slots(self):
        """生成时间段列表"""
        time_slots = []
        start_hour = 7
        end_hour = 21
        
        current_time = datetime.strptime(f'{start_hour}:00', '%H:%M')
        end_time = datetime.strptime(f'{end_hour}:00', '%H:%M')
        
        while current_time < end_time:
            slot_end = current_time + timedelta(minutes=30)
            time_slots.append({
                'start': current_time.time(),
                'end': slot_end.time(),
                'display': f"{current_time.strftime('%H:%M')}-{slot_end.strftime('%H:%M')}"
            })
            current_time = slot_end
            
        return time_slots
    
    def _get_excel_column_name(self, col_num):
        """将列数转换为Excel列名（如1->A, 27->AA）"""
        column_name = ""
        while col_num > 0:
            col_num -= 1
            column_name = chr(col_num % 26 + ord('A')) + column_name
            col_num //= 26
        return column_name
    
    def export_master_timetable(self, timetable_data, classrooms, start_of_week):
        """
        导出主时间表为Excel文件
        
        Args:
            timetable_data: 时间表数据字典
            classrooms: 教室列表
            start_of_week: 周起始日期
            
        Returns:
            BytesIO对象，包含Excel文件数据
        """
        try:
            # 创建工作簿
            wb = Workbook()
            ws = wb.active
            ws.title = "主时间表"
            
            # 设置标题
            week_end = start_of_week + timedelta(days=6)
            title = "教学中心主时间表"
            subtitle = f"日期: {start_of_week.strftime('%Y年%m月%d日')} - {week_end.strftime('%Y年%m月%d日')}"
            
            # 写入标题
            total_cols = 1 + len(classrooms) * 7  # 时间段列 + 每天的教室列数
            # 处理列数超过26的情况
            if total_cols <= 26:
                end_col = chr(ord("A") + total_cols - 1)
            else:
                # 处理超过Z列的情况，如AA, AB等
                end_col = self._get_excel_column_name(total_cols)
            ws.merge_cells(f'A1:{end_col}1')
            ws['A1'] = title
            ws['A1'].font = Font(size=16, bold=True)
            ws['A1'].alignment = Alignment(horizontal='center')
            
            ws.merge_cells(f'A2:{end_col}2')
            ws['A2'] = subtitle
            ws['A2'].font = Font(size=12)
            ws['A2'].alignment = Alignment(horizontal='center')
            
            # 写入表头
            self._write_master_timetable_headers(ws, classrooms)
            
            # 写入课表数据
            self._write_master_timetable_data(ws, timetable_data, classrooms)
            
            # 设置列宽
            ws.column_dimensions['A'].width = 15  # 时间段列
            for i in range(len(classrooms) * 7):
                col_letter = self._get_excel_column_name(i + 2)  # B开始
                ws.column_dimensions[col_letter].width = 18
            
            # 设置行高
            for row in range(5, len(self.time_slots) + 5):
                ws.row_dimensions[row].height = 50
            
            # 添加边框
            self._add_borders(ws, len(self.time_slots) + 4, total_cols)
            
            # 添加统计信息
            self._add_master_statistics(ws, timetable_data, len(self.time_slots) + 6)
            
            # 保存到BytesIO
            excel_buffer = BytesIO()
            wb.save(excel_buffer)
            excel_buffer.seek(0)
            
            logger.info("成功导出主时间表")
            return excel_buffer
            
        except Exception as e:
            logger.error(f"导出主时间表失败: {str(e)}")
            raise
    
    def _write_master_timetable_headers(self, ws, classrooms):
        """写入主时间表表头"""
        # 第一行表头：日期
        ws.cell(row=4, column=1, value='时间段').font = Font(bold=True)
        ws.cell(row=4, column=1).fill = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')
        ws.cell(row=4, column=1).alignment = Alignment(horizontal='center')
        
        col_idx = 2
        for day_idx in range(7):
            day_name = self.weekdays[day_idx]
            # 合并各教室列作为日期标题
            start_col = col_idx
            end_col = col_idx + len(classrooms) - 1
            if start_col <= end_col:
                ws.merge_cells(start_row=4, start_column=start_col, end_row=4, end_column=end_col)
                header_cell = ws.cell(row=4, column=start_col, value=day_name)
                header_cell.font = Font(bold=True)
                header_cell.fill = PatternFill(start_color='E6F3FF', end_color='E6F3FF', fill_type='solid')
                header_cell.alignment = Alignment(horizontal='center')
            col_idx += len(classrooms)
        
        # 第二行表头：教室
        ws.cell(row=5, column=1, value='').fill = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')
        
        col_idx = 2
        for day_idx in range(7):
            for classroom in classrooms:
                cell = ws.cell(row=5, column=col_idx, value=classroom.name)
                cell.font = Font(bold=True, size=10)
                cell.fill = PatternFill(start_color='F0F0F0', end_color='F0F0F0', fill_type='solid')
                cell.alignment = Alignment(horizontal='center')
                col_idx += 1
    
    def _write_master_timetable_data(self, ws, timetable_data, classrooms):
        """写入主时间表数据"""
        for row_idx, time_slot in enumerate(self.time_slots, 6):
            # 时间段列
            time_cell = ws.cell(row=row_idx, column=1, value=time_slot['display'])
            time_cell.font = Font(bold=True)
            time_cell.alignment = Alignment(horizontal='center')
            time_cell.fill = PatternFill(start_color='F5F5F5', end_color='F5F5F5', fill_type='solid')
            
            # 各天各教室的课程
            col_idx = 2
            for day_idx in range(7):
                for classroom in classrooms:
                    course_info = ''
                    cell_color = 'FFFFFF'  # 默认白色
                    
                    # 查找该时间段和教室的课程
                    timetable_key = (time_slot['start'], day_idx, classroom.id)
                    if timetable_key in timetable_data and timetable_data[timetable_key] != 'filled':
                        course_data = timetable_data[timetable_key]
                        course_info = self._format_master_course_info(course_data)
                        cell_color = 'E6F3FF'  # 有课程时的浅蓝色
                    
                    cell = ws.cell(row=row_idx, column=col_idx, value=course_info)
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                    cell.fill = PatternFill(start_color=cell_color, end_color=cell_color, fill_type='solid')
                    
                    col_idx += 1
    
    def _format_master_course_info(self, course_data):
        """格式化主时间表课程信息"""
        schedule = course_data['schedule']
        students = course_data.get('students', [])
        
        info_parts = []
        
        # 年级+科目
        if hasattr(schedule, 'grade_subject_display'):
            info_parts.append(schedule.grade_subject_display)
        elif schedule.subject:
            info_parts.append(schedule.subject.name)
        
        # 教师
        if schedule.teacher:
            info_parts.append(f"老师: {schedule.teacher.name}")
        
        # 学生信息
        if students:
            if len(students) == 1:
                info_parts.append(f"学生: {students[0].name}")
            else:
                info_parts.append(f"学生: {len(students)}名")
        elif schedule.student:
            info_parts.append(f"学生: {schedule.student.name}")
        
        # 时间
        time_info = f"{schedule.start_time.strftime('%H:%M')}-{schedule.end_time.strftime('%H:%M')}"
        info_parts.append(time_info)
        
        return '\n'.join(info_parts)
    
    def _add_borders(self, ws, max_row, max_col):
        """添加表格边框"""
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        for row in range(4, max_row + 1):
            for col in range(1, max_col + 1):
                ws.cell(row=row, column=col).border = thin_border
    
    def _add_master_statistics(self, ws, timetable_data, start_row):
        """添加主时间表统计信息"""
        stats_row = start_row + 1
        
        # 统计标题
        ws.merge_cells(f'A{stats_row}:H{stats_row}')
        ws[f'A{stats_row}'] = "课程统计"
        ws[f'A{stats_row}'].font = Font(size=14, bold=True)
        ws[f'A{stats_row}'].alignment = Alignment(horizontal='center')
        
        stats_row += 2
        
        # 统计课程
        total_courses = 0
        teacher_count = {}
        subject_count = {}
        classroom_usage = {}
        
        for key, value in timetable_data.items():
            if value != 'filled' and isinstance(value, dict):
                total_courses += 1
                schedule = value['schedule']
                
                # 统计教师
                if schedule.teacher:
                    teacher_name = schedule.teacher.name
                    teacher_count[teacher_name] = teacher_count.get(teacher_name, 0) + 1
                
                # 统计科目
                if schedule.subject:
                    subject_name = schedule.grade_subject_display if hasattr(schedule, 'grade_subject_display') else schedule.subject.name
                    subject_count[subject_name] = subject_count.get(subject_name, 0) + 1
                
                # 统计教室使用率
                if schedule.classroom:
                    classroom_name = schedule.classroom.name
                    classroom_usage[classroom_name] = classroom_usage.get(classroom_name, 0) + 1
        
        # 总课程数
        ws[f'A{stats_row}'] = f"总课程数: {total_courses}"
        
        # 教师统计
        stats_row += 2
        ws[f'A{stats_row}'] = "教师课程数:"
        for teacher, count in sorted(teacher_count.items()):
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {teacher}: {count}节课"
        
        # 科目统计
        stats_row += 2
        ws[f'A{stats_row}'] = "科目分布:"
        for subject, count in sorted(subject_count.items()):
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {subject}: {count}节课"
        
        # 教室使用率
        stats_row += 2
        ws[f'A{stats_row}'] = "教室使用率:"
        for classroom, count in sorted(classroom_usage.items()):
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {classroom}: {count}节课"


def export_teacher_schedule_excel(teacher, schedules, start_of_week):
    """
    导出教师课表的便捷函数
    
    Args:
        teacher: Teacher对象
        schedules: 课程安排列表
        start_of_week: 周起始日期
        
    Returns:
        BytesIO对象，包含Excel文件数据
    """
    exporter = TeacherScheduleExcelExporter()
    return exporter.export_teacher_schedule(teacher, schedules, start_of_week)


def export_master_timetable_excel(timetable_data, classrooms, start_of_week):
    """
    导出主时间表的便捷函数
    
    Args:
        timetable_data: 时间表数据字典
        classrooms: 教室列表
        start_of_week: 周起始日期
        
    Returns:
        BytesIO对象，包含Excel文件数据
    """
    exporter = MasterTimetableExcelExporter()
    return exporter.export_master_timetable(timetable_data, classrooms, start_of_week)


class ClassroomScheduleExcelExporter:
    """教室课表Excel导出器"""
    
    def __init__(self):
        self.time_slots = self._generate_time_slots()
        self.weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
        
    def _generate_time_slots(self):
        """生成时间段列表"""
        time_slots = []
        start_hour = 7
        end_hour = 21
        
        current_time = datetime.strptime(f'{start_hour}:00', '%H:%M')
        end_time = datetime.strptime(f'{end_hour}:00', '%H:%M')
        
        while current_time < end_time:
            slot_end = current_time + timedelta(minutes=30)
            time_slots.append({
                'start': current_time.time(),
                'end': slot_end.time(),
                'display': f"{current_time.strftime('%H:%M')}-{slot_end.strftime('%H:%M')}"
            })
            current_time = slot_end
            
        return time_slots
    
    def export_classroom_schedule(self, classroom, schedules, start_of_week):
        """
        导出教室课表为Excel文件
        
        Args:
            classroom: Classroom对象
            schedules: 课程安排列表
            start_of_week: 周起始日期
            
        Returns:
            BytesIO对象，包含Excel文件数据
        """
        try:
            # 创建工作簿
            wb = Workbook()
            ws = wb.active
            ws.title = f"{classroom.name}的课表"
            
            # 设置标题
            week_end = start_of_week + timedelta(days=6)
            title = f"{classroom.name} 课程表"
            subtitle = f"日期: {start_of_week.strftime('%Y年%m月%d日')} - {week_end.strftime('%Y年%m月%d日')}"
            
            # 写入标题
            ws.merge_cells('A1:H1')
            ws['A1'] = title
            ws['A1'].font = Font(size=16, bold=True)
            ws['A1'].alignment = Alignment(horizontal='center')
            
            ws.merge_cells('A2:H2')
            ws['A2'] = subtitle
            ws['A2'].font = Font(size=12)
            ws['A2'].alignment = Alignment(horizontal='center')
            
            # 创建课表数据结构
            schedule_data = self._create_schedule_matrix(schedules, start_of_week)
            
            # 写入表头
            headers = ['时间段'] + self.weekdays
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=4, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color='D3D3D3', end_color='D3D3D3', fill_type='solid')
                cell.alignment = Alignment(horizontal='center')
            
            # 写入课表数据
            for row_idx, time_slot in enumerate(self.time_slots, 5):
                # 时间段列
                time_cell = ws.cell(row=row_idx, column=1, value=time_slot['display'])
                time_cell.font = Font(bold=True)
                time_cell.alignment = Alignment(horizontal='center')
                
                # 各天课程
                for day_idx in range(7):
                    col_idx = day_idx + 2
                    course_info = schedule_data.get((time_slot['start'], day_idx), '')
                    
                    cell = ws.cell(row=row_idx, column=col_idx, value=course_info)
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                    
                    # 如果有课程，设置背景色
                    if course_info:
                        cell.fill = PatternFill(start_color='E6F3FF', end_color='E6F3FF', fill_type='solid')
            
            # 设置列宽
            ws.column_dimensions['A'].width = 15  # 时间段列
            for col in 'BCDEFGH':
                ws.column_dimensions[col].width = 20  # 各天列
            
            # 设置行高
            for row in range(5, len(self.time_slots) + 5):
                ws.row_dimensions[row].height = 40
            
            # 添加边框
            self._add_borders(ws, len(self.time_slots) + 4, 8)
            
            # 添加统计信息
            self._add_statistics(ws, schedules, len(self.time_slots) + 6)
            
            # 保存到BytesIO
            excel_buffer = BytesIO()
            wb.save(excel_buffer)
            excel_buffer.seek(0)
            
            logger.info(f"成功导出{classroom.name}的课表")
            return excel_buffer
            
        except Exception as e:
            logger.error(f"导出教室课表失败: {str(e)}")
            raise
    
    def _create_schedule_matrix(self, schedules, start_of_week):
        """创建课表矩阵数据"""
        schedule_matrix = {}
        
        for schedule in schedules:
            # 计算课程在一周中的天数索引
            day_index = schedule.start_time.weekday()
            
            # 找到对应的时间段
            for time_slot in self.time_slots:
                if (schedule.start_time.time() <= time_slot['start'] and 
                    schedule.end_time.time() > time_slot['start']):
                    
                    # 创建课程信息
                    course_info = self._format_course_info(schedule)
                    schedule_matrix[(time_slot['start'], day_index)] = course_info
        
        return schedule_matrix
    
    def _format_course_info(self, schedule):
        """格式化课程信息"""
        info_parts = []
        
        # 科目
        if schedule.subject:
            info_parts.append(schedule.subject.name)
        
        # 教师信息
        if schedule.teacher:
            info_parts.append(f"教师: {schedule.teacher.name}")
        
        # 学生信息
        if hasattr(schedule, 'grouped_students') and schedule.grouped_students:
            if len(schedule.grouped_students) == 1:
                info_parts.append(f"学生: {schedule.grouped_students[0].name}")
            else:
                info_parts.append(f"学生: {len(schedule.grouped_students)}名")
        elif schedule.student:
            info_parts.append(f"学生: {schedule.student.name}")
        
        # 时间
        time_info = f"{schedule.start_time.strftime('%H:%M')}-{schedule.end_time.strftime('%H:%M')}"
        info_parts.append(time_info)
        
        return '\n'.join(info_parts)
    
    def _add_borders(self, ws, max_row, max_col):
        """添加表格边框"""
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        for row in range(4, max_row + 1):
            for col in range(1, max_col + 1):
                ws.cell(row=row, column=col).border = thin_border
    
    def _add_statistics(self, ws, schedules, start_row):
        """添加统计信息"""
        stats_row = start_row + 1
        
        # 统计标题
        ws[f'A{stats_row}'] = "课程统计:"
        ws[f'A{stats_row}'].font = Font(bold=True, size=12)
        
        stats_row += 1
        
        # 总课程数
        ws[f'A{stats_row}'] = f"总课程数: {len(schedules)}"
        
        # 教师统计
        teacher_count = {}
        subject_count = {}
        student_count = {}
        
        for schedule in schedules:
            # 教师统计
            if schedule.teacher:
                teacher_name = schedule.teacher.name
                teacher_count[teacher_name] = teacher_count.get(teacher_name, 0) + 1
            
            # 科目统计
            if schedule.subject:
                subject_name = schedule.subject.name
                subject_count[subject_name] = subject_count.get(subject_name, 0) + 1
            
            # 学生统计
            if hasattr(schedule, 'grouped_students') and schedule.grouped_students:
                for student in schedule.grouped_students:
                    student_count[student.name] = student_count.get(student.name, 0) + 1
            elif schedule.student:
                student_count[schedule.student.name] = student_count.get(schedule.student.name, 0) + 1
        
        # 教师统计
        stats_row += 2
        ws[f'A{stats_row}'] = "教师课程数:"
        for teacher, count in sorted(teacher_count.items()):
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {teacher}: {count}节课"
        
        # 科目统计
        stats_row += 2
        ws[f'A{stats_row}'] = "科目分布:"
        for subject, count in sorted(subject_count.items()):
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {subject}: {count}节课"
        
        # 学生统计
        stats_row += 2
        ws[f'A{stats_row}'] = "学生课程数:"
        for student, count in sorted(student_count.items()):
            stats_row += 1
            ws[f'A{stats_row}'] = f"  {student}: {count}节课"


def export_classroom_schedule_excel(classroom, schedules, start_of_week):
    """
    导出教室课表的便捷函数
    
    Args:
        classroom: Classroom对象
        schedules: 课程安排列表
        start_of_week: 周起始日期
        
    Returns:
        BytesIO对象，包含Excel文件数据
    """
    exporter = ClassroomScheduleExcelExporter()
    return exporter.export_classroom_schedule(classroom, schedules, start_of_week)
