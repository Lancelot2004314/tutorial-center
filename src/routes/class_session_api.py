from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from extensions import db
from models import ClassSession, ClassSessionStudent, Teacher, Student, Classroom, Subject, TeacherAvailability
from services.class_session_service import ClassSessionService
from datetime import datetime, timedelta
from sqlalchemy import or_
import json

class_session_api_bp = Blueprint('class_session_api', __name__, url_prefix='/api/class-session')

@class_session_api_bp.route('/check-conflicts', methods=['POST'])
@login_required
def check_conflicts():
    """
    检查 ClassSession 冲突，包括教师、教室和学生冲突
    """
    try:
        data = request.get_json()

        teacher_id = data.get('teacher_id')
        classroom_id = data.get('classroom_id')
        student_ids = data.get('student_ids', [])  # 现在支持多个学生
        start_time = datetime.fromisoformat(data.get('start_time'))
        end_time = datetime.fromisoformat(data.get('end_time'))
        session_id = data.get('session_id')

        conflicts = []

        # 检查教师和教室冲突
        resource_conflicts = ClassSessionService.check_comprehensive_conflict(
            teacher_id, classroom_id, start_time, end_time, session_id
        )
        conflicts.extend(resource_conflicts)

        # 检查学生冲突
        if student_ids:
            student_conflicts = ClassSessionService.check_student_conflicts(
                student_ids, start_time, end_time, session_id
            )
            conflicts.extend(student_conflicts)

        formatted_conflicts = []
        for conflict in conflicts:
            formatted_conflict = {
                'type': conflict['type'],
                'message': conflict['message']
            }

            if conflict.get('session'):
                formatted_conflict['conflicting_session'] = {
                    'id': conflict['session'].id,
                    'start_time': conflict['session'].start_time.isoformat(),
                    'end_time': conflict['session'].end_time.isoformat()
                }

            formatted_conflicts.append(formatted_conflict)

        return jsonify({
            'success': True,
            'has_conflicts': len(conflicts) > 0,
            'conflicts': formatted_conflicts
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@class_session_api_bp.route('/create', methods=['POST'])
@login_required
def create_session():
    """
    创建新的 ClassSession，支持多选学生
    """
    try:
        data = request.get_json()

        # 基础会话数据
        session_data = {
            'teacher_id': data.get('teacher_id'),
            'classroom_id': data.get('classroom_id'),
            'subject_id': data.get('subject_id'),
            'start_time': datetime.fromisoformat(data.get('start_time')),
            'end_time': datetime.fromisoformat(data.get('end_time')),
            'is_repeating': data.get('is_repeating', False),
            'repeat_end_date': datetime.fromisoformat(data.get('repeat_end_date')).date() if data.get('repeat_end_date') else None,
            'repeat_days': data.get('repeat_days'),
            'status': data.get('status', 'pending'),
            'priority': data.get('priority', 1),
            'notes': data.get('notes'),
            'max_students': data.get('max_students', 20),
            'fee': data.get('fee'),
            'created_by': current_user.id if hasattr(current_user, 'id') else None
        }

        student_ids = data.get('student_ids', [])

        # 验证必填字段
        required_fields = ['teacher_id', 'classroom_id', 'subject_id', 'start_time', 'end_time']
        for field in required_fields:
            if not session_data.get(field):
                return jsonify({'error': f'缺少必填字段: {field}'}), 400

        # 检查冲突
        resource_conflicts = ClassSessionService.check_comprehensive_conflict(
            session_data['teacher_id'], session_data['classroom_id'],
            session_data['start_time'], session_data['end_time']
        )

        student_conflicts = []
        if student_ids:
            student_conflicts = ClassSessionService.check_student_conflicts(
                student_ids, session_data['start_time'], session_data['end_time']
            )

        all_conflicts = resource_conflicts + student_conflicts
        if all_conflicts:
            return jsonify({
                'error': '发现冲突，无法创建课程',
                'conflicts': [{'type': c['type'], 'message': c['message']} for c in all_conflicts]
            }), 400

        # 创建会话和学生关联
        new_session, error = ClassSessionService.create_session_with_students(session_data, student_ids)
        if error:
            return jsonify({'error': error}), 500

        return jsonify({
            'success': True,
            'session': {
                'id': new_session.id,
                'start_time': new_session.start_time.isoformat(),
                'end_time': new_session.end_time.isoformat(),
                'teacher_name': new_session.teacher.name if new_session.teacher else 'Unknown',
                'classroom_name': new_session.classroom.name if new_session.classroom else 'Unknown',
                'subject_name': new_session.subject.name if new_session.subject else 'Unknown',
                'student_count': len(new_session.students)
            }
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@class_session_api_bp.route('/<int:session_id>', methods=['PUT'])
@login_required
def update_session(session_id):
    """
    更新 ClassSession，包括学生列表
    """
    try:
        session = ClassSession.query.get_or_404(session_id)
        data = request.get_json()

        # 更新基础字段
        update_fields = ['teacher_id', 'classroom_id', 'subject_id', 'status',
                        'priority', 'notes', 'max_students', 'fee']

        for field in update_fields:
            if field in data:
                setattr(session, field, data[field])

        # 更新时间相关字段
        if 'start_time' in data:
            session.start_time = datetime.fromisoformat(data['start_time'])
        if 'end_time' in data:
            session.end_time = datetime.fromisoformat(data['end_time'])
        if 'repeat_end_date' in data:
            session.repeat_end_date = datetime.fromisoformat(data['repeat_end_date']).date() if data['repeat_end_date'] else None

        # 更新学生列表
        if 'student_ids' in data:
            success, error = ClassSessionService.update_session_students(session_id, data['student_ids'])
            if not success:
                return jsonify({'error': error}), 500

        db.session.commit()

        return jsonify({
            'success': True,
            'session': {
                'id': session.id,
                'student_count': len(session.students)
            }
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@class_session_api_bp.route('/<int:session_id>', methods=['DELETE'])
@login_required
def delete_session(session_id):
    """
    删除 ClassSession
    """
    try:
        session = ClassSession.query.get_or_404(session_id)

        # 记录删除信息
        deleted_info = {
            'id': session.id,
            'subject': session.subject.name if session.subject else '未知',
            'teacher': session.teacher.name if session.teacher else '未知',
            'classroom': session.classroom.name if session.classroom else '未知',
            'student_count': len(session.students),
            'start_time': session.start_time.isoformat() if session.start_time else None
        }

        db.session.delete(session)
        db.session.commit()

        return jsonify({
            'success': True,
            'deleted_session': deleted_info
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@class_session_api_bp.route('/batch-create', methods=['POST'])
@login_required
def batch_create_sessions():
    """
    批量创建 ClassSession
    """
    try:
        data = request.get_json()
        session_data_list = data.get('sessions', [])

        if not session_data_list:
            return jsonify({'error': '没有提供课程数据'}), 400

        created_sessions = []
        errors = []

        for i, session_data in enumerate(session_data_list):
            try:
                # 转换时间格式
                session_data['start_time'] = datetime.fromisoformat(session_data['start_time'])
                session_data['end_time'] = datetime.fromisoformat(session_data['end_time'])
                if session_data.get('repeat_end_date'):
                    session_data['repeat_end_date'] = datetime.fromisoformat(session_data['repeat_end_date']).date()

                student_ids = session_data.pop('student_ids', [])

                # 检查冲突
                resource_conflicts = ClassSessionService.check_comprehensive_conflict(
                    session_data.get('teacher_id'), session_data.get('classroom_id'),
                    session_data['start_time'], session_data['end_time']
                )

                student_conflicts = []
                if student_ids:
                    student_conflicts = ClassSessionService.check_student_conflicts(
                        student_ids, session_data['start_time'], session_data['end_time']
                    )

                all_conflicts = resource_conflicts + student_conflicts
                if all_conflicts:
                    conflict_messages = [c['message'] for c in all_conflicts]
                    errors.append(f"Session {i+1}: {'; '.join(conflict_messages)}")
                    continue

                # 创建会话
                new_session, error = ClassSessionService.create_session_with_students(session_data, student_ids)
                if error:
                    errors.append(f"Session {i+1}: {error}")
                    continue

                created_sessions.append({
                    'id': new_session.id,
                    'start_time': new_session.start_time.isoformat(),
                    'student_count': len(new_session.students)
                })

            except Exception as e:
                errors.append(f"Session {i+1}: {str(e)}")
                continue

        return jsonify({
            'success': True,
            'created_count': len(created_sessions),
            'created_sessions': created_sessions,
            'errors': errors
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@class_session_api_bp.route('/analytics', methods=['GET'])
@login_required
def get_analytics():
    """
    获取 ClassSession 分析数据
    """
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        group_by = request.args.get('group_by', 'day')

        if not start_date or not end_date:
            # 默认最近30天
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=30)

        start_date = datetime.fromisoformat(start_date)
        end_date = datetime.fromisoformat(end_date)

        analytics = ClassSessionService.get_session_analytics(start_date, end_date, group_by)

        return jsonify({
            'success': True,
            'analytics': analytics
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@class_session_api_bp.route('/weekly-schedule', methods=['GET'])
@login_required
def get_weekly_schedule():
    """
    获取周课表数据
    """
    try:
        week_start = request.args.get('week_start')
        classroom_id = request.args.get('classroom_id')
        teacher_id = request.args.get('teacher_id')

        if week_start:
            week_start = datetime.fromisoformat(week_start)
        else:
            # 默认当前周
            now = datetime.now()
            week_start = now - timedelta(days=now.weekday())

        sessions = ClassSessionService.get_sessions_for_week(
            week_start,
            classroom_id=int(classroom_id) if classroom_id else None,
            teacher_id=int(teacher_id) if teacher_id else None
        )

        formatted_sessions = []
        for session in sessions:
            if hasattr(session, 'students'):  # Real ClassSession
                students = [{'id': s.id, 'name': s.name} for s in session.students]
                student_count = len(students)
            else:  # VirtualClassSession
                students = session.students
                student_count = session.student_count

            formatted_sessions.append({
                'id': session.id,
                'start_time': session.start_time.isoformat(),
                'end_time': session.end_time.isoformat(),
                'teacher_name': session.teacher.name if session.teacher else 'Unknown',
                'classroom_name': session.classroom.name if session.classroom else 'Unknown',
                'subject_name': session.subject.name if session.subject else 'Unknown',
                'students': students,
                'student_count': student_count,
                'status': session.status,
                'is_virtual': not hasattr(session, 'students')  # Mark virtual instances
            })

        return jsonify({
            'success': True,
            'sessions': formatted_sessions
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500
