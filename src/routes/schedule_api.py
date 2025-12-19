from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from extensions import db
from models import Schedule, Teacher, Student, Classroom, Subject, TeacherAvailability
from services.schedule_service import ScheduleService
from services.weekly_scheduler import get_scheduler_status, manual_weekly_update
from datetime import datetime, timedelta
from sqlalchemy import or_
import json

schedule_api_bp = Blueprint('schedule_api', __name__, url_prefix='/api/schedule')

@schedule_api_bp.route('/subject/<int:subject_id>', methods=['GET'])
@login_required
def get_subject_info(subject_id):
    """
    获取科目信息（课时时长等）
    """
    try:
        subject = Subject.query.get(subject_id)
        
        if not subject:
            return jsonify({'success': False, 'error': '科目不存在'}), 404
        
        return jsonify({
            'success': True,
            'subject_id': subject.id,
            'name': subject.name,
            'lesson_duration_hours': subject.lesson_duration_hours or 2.0,
            'description': subject.description or ''
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@schedule_api_bp.route('/find-optimal-slot', methods=['POST'])
@login_required
def find_optimal_slot():
    """
    智能查找最佳课程时间段
    """
    try:
        data = request.get_json()
        
        teacher_id = data.get('teacher_id')
        student_id = data.get('student_id')
        subject_id = data.get('subject_id')
        duration_minutes = data.get('duration_minutes', 90)
        preferred_days = data.get('preferred_days', [])  # 0-6 (Monday-Sunday)
        preferred_times = data.get('preferred_times', [])  # [(start_time, end_time), ...]
        
        if not all([teacher_id, subject_id]):
            return jsonify({'error': '缺少必要参数'}), 400
        
        # 转换偏好时间格式
        if preferred_times:
            preferred_times = [(datetime.strptime(t[0], '%H:%M').time(), 
                              datetime.strptime(t[1], '%H:%M').time()) 
                              for t in preferred_times]
        
        optimal_slots = ScheduleService.find_optimal_schedule_slot(
            teacher_id=teacher_id,
            student_id=student_id,
            subject_id=subject_id,
            duration_minutes=duration_minutes,
            preferred_days=preferred_days,
            preferred_times=preferred_times
        )
        
        # 格式化返回数据
        formatted_slots = []
        for slot in optimal_slots[:10]:  # 返回前10个最佳选择
            formatted_slots.append({
                'start_time': slot['start_time'].isoformat(),
                'end_time': slot['end_time'].isoformat(),
                'score': slot['score'],
                'available_classrooms': [
                    {'id': c.id, 'name': c.name} for c in slot['available_classrooms']
                ]
            })
        
        return jsonify({
            'success': True,
            'optimal_slots': formatted_slots
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/batch-create', methods=['POST'])
@login_required
def batch_create_schedules():
    """
    批量创建课程安排
    """
    try:
        data = request.get_json()
        schedule_data_list = data.get('schedules', [])
        validate_conflicts = data.get('validate_conflicts', True)
        
        if not schedule_data_list:
            return jsonify({'error': '没有提供课程数据'}), 400
        
        # 转换时间格式
        for schedule_data in schedule_data_list:
            if 'start_time' in schedule_data:
                schedule_data['start_time'] = datetime.fromisoformat(schedule_data['start_time'])
            if 'end_time' in schedule_data:
                schedule_data['end_time'] = datetime.fromisoformat(schedule_data['end_time'])
        
        result = ScheduleService.batch_create_schedules(
            schedule_data_list, validate_conflicts
        )
        
        return jsonify({
            'success': True,
            'created_count': result['success'],
            'errors': result['errors']
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/batch-delete', methods=['POST'])
@login_required
def batch_delete_schedules():
    """
    批量删除课程安排
    """
    try:
        data = request.get_json()
        schedule_ids = data.get('schedule_ids', [])
        
        if not schedule_ids:
            return jsonify({'error': '没有提供要删除的课程ID'}), 400
        
        if not isinstance(schedule_ids, list):
            return jsonify({'error': '课程ID必须是数组格式'}), 400
        
        try:
            schedule_ids = [int(id) for id in schedule_ids]
        except ValueError:
            return jsonify({'error': '无效的课程ID格式'}), 400
        
        schedules_to_delete = Schedule.query.filter(Schedule.id.in_(schedule_ids)).all()
        
        if not schedules_to_delete:
            return jsonify({'error': '没有找到要删除的课程'}), 404
        
        # 收集退还信息
        refund_summary = {}
        for schedule in schedules_to_delete:
            if schedule.student_id:
                student = Student.query.get(schedule.student_id)
                student_name = student.name if student else f"学生ID {schedule.student_id}"
                quota = schedule.calculate_quota_consumption()
                
                if student_name not in refund_summary:
                    refund_summary[student_name] = 0.0
                refund_summary[student_name] += quota
        
        # 退还课时
        if not ScheduleService.refund_quota_for_deleted_schedules(schedules_to_delete):
            return jsonify({'error': '课时退还失败'}), 500

        # 执行删除
        for schedule in schedules_to_delete:
            db.session.delete(schedule)

        db.session.commit()
        
        return jsonify({
            'success': True,
            'deleted_count': len(schedules_to_delete),
            'refund_summary': refund_summary,
            'message': f'成功删除 {len(schedules_to_delete)} 个课程' + 
                      (f'，已为 {len(refund_summary)} 位学生退还课时' if refund_summary else '')
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'删除失败: {str(e)}'}), 500

@schedule_api_bp.route('/<int:schedule_id>', methods=['DELETE'])
@login_required
def delete_single_schedule(schedule_id):
    """
    删除单个课程安排
    """
    try:
        schedule = Schedule.query.get_or_404(schedule_id)
        
        # 收集退还信息
        refund_info = None
        if schedule.student_id:
            student = Student.query.get(schedule.student_id)
            quota_to_refund = schedule.calculate_quota_consumption()
            
            # 退还课时
            if ScheduleService.refund_quota_for_deleted_schedules([schedule]):
                refund_info = {
                    'student_name': student.name if student else f"学生ID {schedule.student_id}",
                    'quota_refunded': quota_to_refund
                }
        
        # 删除课程
        db.session.delete(schedule)
        db.session.commit()
        
        response_data = {
            'success': True,
            'message': '课程删除成功'
        }
        
        if refund_info:
            response_data['refund_info'] = refund_info
            response_data['message'] += f'！已为学生 {refund_info["student_name"]} 自动退还 {refund_info["quota_refunded"]} 课时'
        
        return jsonify(response_data)
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'删除失败: {str(e)}'}), 500

@schedule_api_bp.route('/analytics', methods=['GET'])
@login_required
def get_analytics():
    """
    获取课程安排分析数据
    """
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        group_by = request.args.get('group_by', 'day')
        
        if not start_date or not end_date:
            # 默认查询当前月份
            now = datetime.now()
            start_date = now.replace(day=1)
            end_date = (start_date + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        else:
            start_date = datetime.fromisoformat(start_date)
            end_date = datetime.fromisoformat(end_date)
        
        analytics = ScheduleService.get_schedule_analytics(start_date, end_date, group_by)
        
        return jsonify({
            'success': True,
            'analytics': analytics
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/optimize-week', methods=['POST'])
@login_required
def optimize_weekly_schedule():
    """
    优化周课程安排
    """
    try:
        data = request.get_json()
        week_start_str = data.get('week_start')
        optimization_goals = data.get('optimization_goals', [])
        
        if week_start_str:
            week_start = datetime.fromisoformat(week_start_str)
        else:
            # 默认为本周开始
            now = datetime.now()
            week_start = now - timedelta(days=now.weekday())
        
        result = ScheduleService.optimize_weekly_schedule(week_start, optimization_goals)
        
        # 格式化优化建议
        formatted_suggestions = []
        for suggestion in result['optimization_suggestions']:
            formatted_suggestion = {
                'type': suggestion['type'],
                'suggestion': suggestion.get('suggestion', ''),
            }
            
            if 'schedule' in suggestion and suggestion['schedule']:
                formatted_suggestion['schedule'] = {
                    'id': suggestion['schedule'].id,
                    'subject': suggestion['schedule'].subject.name if suggestion['schedule'].subject else '未知',
                    'teacher': suggestion['schedule'].teacher.name if suggestion['schedule'].teacher else '未知',
                    'start_time': suggestion['schedule'].start_time.isoformat()
                }
            
            if 'alternatives' in suggestion:
                formatted_suggestion['alternatives'] = [
                    {
                        'start_time': alt['start_time'].isoformat(),
                        'end_time': alt['end_time'].isoformat(),
                        'score': alt['score'],
                        'available_classrooms': [
                            {'id': c.id, 'name': c.name} for c in alt['available_classrooms']
                        ]
                    }
                    for alt in suggestion['alternatives']
                ]
            
            formatted_suggestions.append(formatted_suggestion)
        
        return jsonify({
            'success': True,
            'current_schedules': result['current_schedules'],
            'optimization_suggestions': formatted_suggestions,
            'classroom_utilization': result['classroom_utilization']
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/conflicts', methods=['POST'])
@login_required
def check_conflicts():
    """
    检查课程冲突
    """
    try:
        data = request.get_json()

        teacher_id = data.get('teacher_id')
        student_id = data.get('student_id')
        classroom_id = data.get('classroom_id')
        start_time = datetime.fromisoformat(data.get('start_time'))
        end_time = datetime.fromisoformat(data.get('end_time'))
        schedule_id = data.get('schedule_id')

        conflicts = ScheduleService.check_comprehensive_conflict(
            teacher_id, student_id, classroom_id, start_time, end_time, schedule_id
        )

        formatted_conflicts = []
        for conflict in conflicts:
            formatted_conflict = {
                'type': conflict['type'],
                'message': conflict['message']
            }

            if conflict['schedule']:
                formatted_conflict['conflicting_schedule'] = {
                    'id': conflict['schedule'].id,
                    'start_time': conflict['schedule'].start_time.isoformat(),
                    'end_time': conflict['schedule'].end_time.isoformat()
                }

            formatted_conflicts.append(formatted_conflict)

        return jsonify({
            'success': True,
            'has_conflicts': len(conflicts) > 0,
            'conflicts': formatted_conflicts
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/classroom-capacity', methods=['GET'])
@login_required
def get_classroom_capacity():
    """
    查询教室容量信息
    """
    try:
        classroom_id = request.args.get('classroom_id', type=int)
        start_time_str = request.args.get('start_time')
        end_time_str = request.args.get('end_time')

        if not classroom_id:
            return jsonify({'error': 'classroom_id is required'}), 400

        classroom = Classroom.query.get_or_404(classroom_id)

        if start_time_str and end_time_str:
            # 查询特定时间段的容量
            start_time = datetime.fromisoformat(start_time_str)
            end_time = datetime.fromisoformat(end_time_str)

            weekday = start_time.weekday()
            start_minute = start_time.hour * 60 + start_time.minute
            end_minute = end_time.hour * 60 + end_time.minute

            effective_capacity = classroom.get_effective_capacity(weekday, start_minute, end_minute)
            occupied_count = classroom.get_current_occupied_count(start_time, end_time)

            return jsonify({
                'success': True,
                'classroom': {
                    'id': classroom.id,
                    'name': classroom.name,
                    'default_capacity': classroom.default_capacity
                },
                'time_slot': {
                    'start_time': start_time.isoformat(),
                    'end_time': end_time.isoformat(),
                    'weekday': weekday
                },
                'capacity_info': {
                    'effective_capacity': effective_capacity,
                    'occupied_count': occupied_count,
                    'available_slots': max(0, effective_capacity - occupied_count),
                    'is_available': occupied_count < effective_capacity
                }
            })
        else:
            # 查询教室的基本容量信息
            return jsonify({
                'success': True,
                'classroom': {
                    'id': classroom.id,
                    'name': classroom.name,
                    'default_capacity': classroom.default_capacity
                },
                'time_capacities': [
                    {
                        'id': tc.id,
                        'weekday': tc.weekday,
                        'weekday_display': tc.weekday_display,
                        'start_time': tc.start_time_display,
                        'end_time': tc.end_time_display,
                        'capacity': tc.capacity
                    }
                    for tc in classroom.time_capacities
                ]
            })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/week-view', methods=['GET'])
@login_required
def get_week_view():
    """
    获取周视图数据
    """
    try:
        week_start_str = request.args.get('week_start')
        classroom_id = request.args.get('classroom_id')
        teacher_id = request.args.get('teacher_id')
        
        if week_start_str:
            week_start = datetime.fromisoformat(week_start_str)
        else:
            now = datetime.now()
            week_start = now - timedelta(days=now.weekday())
        
        schedules = ScheduleService.get_schedules_for_week(
            week_start, classroom_id, teacher_id
        )
        
        # 格式化返回数据
        formatted_schedules = []
        for schedule in schedules:
            formatted_schedule = {
                'id': schedule.id,
                'start_time': schedule.start_time.isoformat(),
                'end_time': schedule.end_time.isoformat(),
                'subject': schedule.subject.name if schedule.subject else '未知',
                'teacher': schedule.teacher.name if schedule.teacher else '未知',
                'student': schedule.student.name if schedule.student else '未分配',
                'classroom': schedule.classroom.name if schedule.classroom else '未知',
                'status': schedule.status,
                'is_repeating': schedule.is_repeating,
                'priority': getattr(schedule, 'priority', 1),
                'notes': getattr(schedule, 'notes', ''),
                'duration_minutes': getattr(schedule, 'duration_minutes', 0)
            }
            formatted_schedules.append(formatted_schedule)
        
        return jsonify({
            'success': True,
            'schedules': formatted_schedules,
            'week_start': week_start.isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/weekly-scheduler/status', methods=['GET'])
@login_required
def get_weekly_scheduler_status():
    """
    获取周调度器状态
    """
    try:
        status = get_scheduler_status()
        return jsonify({
            'success': True,
            'status': status
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/weekly-scheduler/manual-update', methods=['POST'])
@login_required
def manual_weekly_scheduler_update():
    """
    手动触发周课程更新
    """
    try:
        data = request.get_json() or {}
        target_week_str = data.get('target_week')
        
        target_week_start = None
        if target_week_str:
            target_week_start = datetime.fromisoformat(target_week_str)
        
        result = manual_weekly_update(target_week_start)
        
        return jsonify({
            'success': True,
            'result': result
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@schedule_api_bp.route('/weekly-scheduler/preview', methods=['POST'])
@login_required
def preview_weekly_schedule_generation():
    """
    预览下周将要生成的课程实例（不实际创建）
    """
    try:
        data = request.get_json() or {}
        target_week_str = data.get('target_week')
        
        if target_week_str:
            target_week_start = datetime.fromisoformat(target_week_str)
        else:
            # 默认预览下周
            now = datetime.now()
            current_week_start = now - timedelta(days=now.weekday())
            target_week_start = current_week_start + timedelta(weeks=1)
        
        target_week_end = target_week_start + timedelta(days=7)
        
        # 获取所有有效的重复课程
        repeating_schedules = Schedule.query.filter(
            Schedule.is_repeating == True,
            Schedule.start_time <= target_week_end,
            or_(Schedule.repeat_end_date == None, Schedule.repeat_end_date >= target_week_start.date())
        ).all()
        
        preview_instances = []
        potential_conflicts = []
        
        for master_schedule in repeating_schedules:
            if not master_schedule.repeat_days:
                continue
                
            repeat_days = [int(d) for d in master_schedule.repeat_days.split(',')]
            
            for day_offset in range(7):
                current_day = target_week_start + timedelta(days=day_offset)
                
                if current_day.weekday() in repeat_days:
                    # 检查是否在重复范围内
                    if current_day.date() < master_schedule.start_time.date():
                        continue
                    if master_schedule.repeat_end_date and current_day.date() > master_schedule.repeat_end_date:
                        continue
                    
                    instance_start = datetime.combine(current_day.date(), master_schedule.start_time.time())
                    instance_end = datetime.combine(current_day.date(), master_schedule.end_time.time())
                    
                    # 检查是否已经存在
                    existing_instance = Schedule.query.filter(
                        Schedule.parent_schedule_id == master_schedule.id,
                        Schedule.start_time == instance_start
                    ).first()
                    
                    if existing_instance:
                        continue
                    
                    instance_info = {
                        'master_schedule_id': master_schedule.id,
                        'start_time': instance_start.isoformat(),
                        'end_time': instance_end.isoformat(),
                        'teacher': master_schedule.teacher.name if master_schedule.teacher else '未知',
                        'student': master_schedule.student.name if master_schedule.student else '未分配',
                        'subject': master_schedule.subject.name if master_schedule.subject else '未知',
                        'classroom': master_schedule.classroom.name if master_schedule.classroom else '未知',
                        'day_of_week': current_day.strftime('%A'),
                        'day_name': ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'][current_day.weekday()]
                    }
                    
                    # 检查冲突
                    conflicts = ScheduleService.check_comprehensive_conflict(
                        master_schedule.teacher_id,
                        master_schedule.student_id,
                        master_schedule.classroom_id,
                        instance_start,
                        instance_end,
                        check_availability=True
                    )
                    
                    if conflicts:
                        instance_info['has_conflicts'] = True
                        instance_info['conflicts'] = [c['message'] for c in conflicts]
                        potential_conflicts.append(instance_info)
                    else:
                        instance_info['has_conflicts'] = False
                        preview_instances.append(instance_info)
        
        return jsonify({
            'success': True,
            'target_week': target_week_start.strftime('%Y-%m-%d'),
            'preview_instances': preview_instances,
            'potential_conflicts': potential_conflicts,
            'summary': {
                'total_instances': len(preview_instances),
                'total_conflicts': len(potential_conflicts),
                'teachers_affected': len(set(inst['teacher'] for inst in preview_instances + potential_conflicts))
            }
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# 非API路由 - 用于页面展示
@schedule_api_bp.route('/analytics-dashboard')
@login_required
def analytics_dashboard():
    """
    课程分析仪表板页面
    """
    return render_template('schedule_analytics.html')

@schedule_api_bp.route('/batch-management')
@login_required
def batch_management():
    """
    批量管理页面
    """
    teachers = Teacher.query.all()
    students = Student.query.all()
    classrooms = Classroom.query.all()
    subjects = Subject.query.all()
    
    return render_template('batch_schedule_management.html',
                         teachers=teachers,
                         students=students,
                         classrooms=classrooms,
                         subjects=subjects)

@schedule_api_bp.route('/optimization-center')
@login_required
def optimization_center():
    """
    优化中心页面
    """
    return render_template('schedule_optimization.html')

@schedule_api_bp.route('/weekly-scheduler-management')
@login_required
def weekly_scheduler_management():
    return render_template('weekly_scheduler_management.html') 