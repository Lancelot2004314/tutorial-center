"""
排课计划管理路由
"""
from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for
from sqlalchemy import or_, and_
from datetime import datetime, timedelta
import json

from models.course_plan import CoursePlan, ScheduleTemplate, CourseScheduleGenerated
from models.student_enrollment import StudentEnrollment, PaymentRecord, SubjectPricing
from models.teacher import Teacher
from models.subject import Subject
from models.classroom import Classroom
from extensions import db

course_plan_bp = Blueprint('course_plan', __name__, url_prefix='/course-plan')

@course_plan_bp.route('/management')
def management_page():
    """排课计划管理主页面"""
    try:
        # 获取所有排课计划
        course_plans = CoursePlan.query.filter_by(is_active=True).all()
        
        # 获取排课模板
        templates = ScheduleTemplate.query.filter_by(is_active=True).all()
        
        # 统计信息
        stats = {
            'total_plans': len(course_plans),
            'total_templates': len(templates),
            'active_subjects': len(set(plan.subject_name for plan in course_plans)),
            'total_class_hours': sum(plan.weekly_frequency for plan in course_plans)
        }
        
        return render_template('course_plan_management.html', 
                             course_plans=course_plans,
                             templates=templates,
                             stats=stats)
        
    except Exception as e:
        flash(f'加载排课计划失败: {str(e)}', 'error')
        return redirect(url_for('main.index'))

@course_plan_bp.route('/api/plans')
def api_get_plans():
    """获取排课计划列表API"""
    try:
        # 获取查询参数
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        search = request.args.get('search', '')
        grade_filter = request.args.get('grade', '')
        subject_filter = request.args.get('subject', '')
        
        # 构建查询
        query = CoursePlan.query.filter_by(is_active=True)
        
        if search:
            query = query.filter(or_(
                CoursePlan.subject_name.contains(search),
                CoursePlan.grade_range.contains(search),
                CoursePlan.teachers.contains(search)
            ))
        
        if grade_filter:
            query = query.filter(CoursePlan.grade_range.contains(grade_filter))
            
        if subject_filter:
            query = query.filter(CoursePlan.subject_name.contains(subject_filter))
        
        # 分页查询
        pagination = query.paginate(
            page=page, per_page=per_page, error_out=False
        )
        
        plans = [plan.to_dict() for plan in pagination.items]
        
        return jsonify({
            'success': True,
            'plans': plans,
            'pagination': {
                'total': pagination.total,
                'pages': pagination.pages,
                'current_page': page,
                'per_page': per_page,
                'has_prev': pagination.has_prev,
                'has_next': pagination.has_next
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/plan/<int:plan_id>')
def api_get_plan(plan_id):
    """获取单个排课计划详情"""
    try:
        plan = CoursePlan.query.get_or_404(plan_id)
        return jsonify({
            'success': True,
            'plan': plan.to_dict()
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/plan/<int:plan_id>/update', methods=['POST'])
def api_update_plan(plan_id):
    """更新排课计划"""
    try:
        plan = CoursePlan.query.get_or_404(plan_id)
        data = request.get_json()
        
        # 更新字段
        if 'grade_range' in data:
            plan.grade_range = data['grade_range']
        if 'subject_name' in data:
            plan.subject_name = data['subject_name']
        if 'weekdays' in data:
            plan.weekdays = data['weekdays']
        if 'time_slots' in data:
            plan.time_slots = data['time_slots']
        if 'teachers' in data:
            plan.teachers = data['teachers']
        if 'weekly_frequency' in data:
            plan.weekly_frequency = int(data['weekly_frequency'])
        if 'duration_per_class' in data:
            plan.duration_per_class = data['duration_per_class']
        if 'classroom_code' in data:
            plan.classroom_code = data['classroom_code']
        if 'class_size' in data:
            plan.class_size = int(data['class_size'])
        
        plan.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '排课计划更新成功',
            'plan': plan.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/plan/<int:plan_id>/toggle-status', methods=['POST'])
def api_toggle_plan_status(plan_id):
    """切换排课计划状态"""
    try:
        plan = CoursePlan.query.get_or_404(plan_id)
        plan.is_active = not plan.is_active
        plan.updated_at = datetime.utcnow()
        db.session.commit()
        
        status = '启用' if plan.is_active else '禁用'
        return jsonify({
            'success': True,
            'message': f'排课计划已{status}',
            'is_active': plan.is_active
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/generate-schedule', methods=['POST'])
def api_generate_schedule():
    """基于排课计划生成具体课程表（集成到主系统）"""
    try:
        from models.schedule import Schedule
        from models.teacher import Teacher
        from models.classroom import Classroom
        from models.student import Student
        from models.subject import Subject
        
        data = request.get_json()
        plan_id = data.get('plan_id')
        start_date = datetime.strptime(data.get('start_date'), '%Y-%m-%d')
        end_date = datetime.strptime(data.get('end_date'), '%Y-%m-%d')
        
        plan = CoursePlan.query.get_or_404(plan_id)
        
        # 查找或创建科目
        subject = Subject.query.filter_by(name=plan.subject_name).first()
        if not subject:
            subject = Subject(name=plan.subject_name, description=f'从排课计划导入: {plan.subject_name}')
            db.session.add(subject)
            db.session.flush()
        
        # 查找教师（按姓名匹配）
        teacher_names = [name.strip() for name in plan.teachers.replace('\\n', '\n').split('\n') if name.strip()]
        teachers = []
        for teacher_name in teacher_names:
            # 去除特殊标记，只保留姓名
            clean_name = teacher_name.split(':')[0].strip()
            teacher = Teacher.query.filter_by(name=clean_name).first()
            if teacher:
                teachers.append(teacher)
        
        if not teachers:
            return jsonify({
                'success': False, 
                'error': f'未找到匹配的教师: {teacher_names}，请先在教师管理中添加相应教师'
            })
        
        # 查找教室
        classroom = Classroom.query.filter_by(name=plan.classroom_code).first()
        if not classroom:
            return jsonify({
                'success': False,
                'error': f'未找到教室 {plan.classroom_code}，请先在教室管理中添加该教室'
            })
        
        # 解析时间段
        time_slots = [slot.strip() for slot in plan.time_slots.split(';') if slot.strip()]
        generated_count = 0
        errors = []
        
        # 遍历日期范围
        current_date = start_date
        while current_date <= end_date:
            # 检查是否符合上课星期要求
            weekday_map = {
                '週一': 0, '週二': 1, '週三': 2, '週四': 3, '週五': 4, '週六': 5, '週日': 6
            }
            
            current_weekday = current_date.weekday()
            weekday_matches = False
            
            for chinese_day in weekday_map:
                if chinese_day in plan.weekdays and weekday_map[chinese_day] == current_weekday:
                    weekday_matches = True
                    break
            
            if weekday_matches:
                # 为每个时间段创建课程
                for time_slot in time_slots:
                    if ':' in time_slot and '-' in time_slot:
                        times = time_slot.replace('：', ':').split('-')
                        if len(times) == 2:
                            start_time = times[0].strip()
                            end_time = times[1].strip()
                            
                            # 检查时间冲突
                            existing_schedule = Schedule.query.filter_by(
                                date=current_date,
                                start_time=start_time,
                                classroom_id=classroom.id
                            ).first()
                            
                            if existing_schedule:
                                errors.append(f'{current_date} {start_time}-{end_time} 教室{classroom.name}已被占用')
                                continue
                            
                            # 选择教师（轮换或根据规则）
                            teacher = teachers[0]  # 简单选择第一个教师，可以后续优化
                            
                            # 创建主系统的Schedule记录
                            schedule = Schedule(
                                subject_id=subject.id,
                                teacher_id=teacher.id,
                                classroom_id=classroom.id,
                                date=current_date,
                                start_time=start_time,
                                end_time=end_time,
                                max_students=plan.class_size,
                                notes=f'从排课计划生成: {plan.grade_range} {plan.subject_name}'
                            )
                            db.session.add(schedule)
                            
                            # 同时创建排课计划的生成记录
                            course_schedule = CourseScheduleGenerated(
                                course_plan_id=plan.id,
                                class_date=current_date,
                                start_time=start_time,
                                end_time=end_time,
                                actual_teacher=teacher.name,
                                actual_classroom=classroom.name,
                                status='scheduled',
                                created_at=datetime.utcnow()
                            )
                            db.session.add(course_schedule)
                            generated_count += 1
            
            current_date += timedelta(days=1)
        
        db.session.commit()
        
        result_message = f'成功生成 {generated_count} 个课程安排并同步到主课程表'
        if errors:
            result_message += f'，{len(errors)} 个时间段存在冲突已跳过'
        
        return jsonify({
            'success': True,
            'message': result_message,
            'generated_count': generated_count,
            'errors': errors[:10],  # 只返回前10个错误
            'integration_info': {
                'subject_created': subject.name,
                'teachers_used': [t.name for t in teachers],
                'classroom_used': classroom.name
            }
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/stats')
def api_get_stats():
    """获取排课统计信息"""
    try:
        # 基本统计
        total_plans = CoursePlan.query.filter_by(is_active=True).count()
        total_enrollments = StudentEnrollment.query.filter_by(is_active=True).count()
        
        # 按年级统计
        grade_stats = db.session.query(
            CoursePlan.grade_range,
            db.func.count(CoursePlan.id).label('count')
        ).filter_by(is_active=True).group_by(CoursePlan.grade_range).all()
        
        # 按科目统计
        subject_stats = db.session.query(
            CoursePlan.subject_name,
            db.func.count(CoursePlan.id).label('count'),
            db.func.sum(CoursePlan.class_size).label('total_students')
        ).filter_by(is_active=True).group_by(CoursePlan.subject_name).all()
        
        # 教师工作量统计
        teacher_stats = []
        plans = CoursePlan.query.filter_by(is_active=True).all()
        teacher_workload = {}
        
        for plan in plans:
            teachers = plan.teachers.split('\\n')
            for teacher in teachers:
                teacher = teacher.strip()
                if teacher:
                    if teacher not in teacher_workload:
                        teacher_workload[teacher] = {
                            'name': teacher,
                            'classes': 0,
                            'total_hours': 0,
                            'subjects': set()
                        }
                    teacher_workload[teacher]['classes'] += plan.weekly_frequency
                    teacher_workload[teacher]['total_hours'] += plan.weekly_frequency * float(plan.duration_per_class.replace('hr', ''))
                    teacher_workload[teacher]['subjects'].add(plan.subject_name)
        
        # 转换为列表格式
        for teacher_data in teacher_workload.values():
            teacher_data['subjects'] = list(teacher_data['subjects'])
            teacher_stats.append(teacher_data)
        
        return jsonify({
            'success': True,
            'stats': {
                'total_plans': total_plans,
                'total_enrollments': total_enrollments,
                'grade_distribution': [{'grade': g[0], 'count': g[1]} for g in grade_stats],
                'subject_distribution': [{'subject': s[0], 'count': s[1], 'students': s[2] or 0} for s in subject_stats],
                'teacher_workload': teacher_stats
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/integration-status')
def api_integration_status():
    """获取系统集成状态"""
    try:
        from models.schedule import Schedule
        from models.teacher import Teacher
        from models.classroom import Classroom
        from models.subject import Subject
        
        # 统计现有系统数据
        teachers_count = Teacher.query.count()
        classrooms_count = Classroom.query.count()
        subjects_count = Subject.query.count()
        schedules_count = Schedule.query.count()
        
        # 统计排课计划数据
        course_plans_count = CoursePlan.query.filter_by(is_active=True).count()
        generated_schedules_count = CourseScheduleGenerated.query.count()
        
        # 检查数据匹配情况
        plan_teachers = set()
        plan_classrooms = set()
        plan_subjects = set()
        
        plans = CoursePlan.query.filter_by(is_active=True).all()
        for plan in plans:
            # 提取教师名称
            teacher_names = [name.strip().split(':')[0] for name in plan.teachers.replace('\\n', '\n').split('\n') if name.strip()]
            plan_teachers.update(teacher_names)
            
            # 提取教室
            plan_classrooms.add(plan.classroom_code)
            
            # 提取科目
            plan_subjects.add(plan.subject_name)
        
        # 检查匹配的教师、教室、科目
        existing_teachers = {t.name for t in Teacher.query.all()}
        existing_classrooms = {c.name for c in Classroom.query.all()}
        existing_subjects = {s.name for s in Subject.query.all()}
        
        missing_teachers = plan_teachers - existing_teachers
        missing_classrooms = plan_classrooms - existing_classrooms
        missing_subjects = plan_subjects - existing_subjects
        
        return jsonify({
            'success': True,
            'integration_status': {
                'existing_system': {
                    'teachers': teachers_count,
                    'classrooms': classrooms_count,
                    'subjects': subjects_count,
                    'schedules': schedules_count
                },
                'course_plans': {
                    'total_plans': course_plans_count,
                    'generated_schedules': generated_schedules_count,
                    'unique_teachers': len(plan_teachers),
                    'unique_classrooms': len(plan_classrooms),
                    'unique_subjects': len(plan_subjects)
                },
                'integration_readiness': {
                    'missing_teachers': list(missing_teachers),
                    'missing_classrooms': list(missing_classrooms),
                    'missing_subjects': list(missing_subjects),
                    'ready_to_integrate': len(missing_teachers) == 0 and len(missing_classrooms) == 0
                },
                'recommendations': {
                    'add_teachers': list(missing_teachers)[:5],
                    'add_classrooms': list(missing_classrooms)[:5],
                    'add_subjects': list(missing_subjects)[:5]
                }
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/api/auto-create-missing', methods=['POST'])
def api_auto_create_missing():
    """自动创建缺失的教师和教室"""
    try:
        from models.teacher import Teacher
        from models.classroom import Classroom
        from models.subject import Subject
        
        created_items = {
            'teachers': [],
            'classrooms': [],
            'subjects': []
        }
        
        # 获取所有排课计划数据
        plans = CoursePlan.query.filter_by(is_active=True).all()
        
        # 收集所有需要的教师、教室、科目
        plan_teachers = set()
        plan_classrooms = set()
        plan_subjects = set()
        
        for plan in plans:
            # 提取教师名称
            teacher_names = [name.strip().split(':')[0] for name in plan.teachers.replace('\\n', '\n').split('\n') if name.strip()]
            plan_teachers.update(teacher_names)
            
            # 提取教室
            plan_classrooms.add(plan.classroom_code)
            
            # 提取科目
            plan_subjects.add(plan.subject_name)
        
        # 创建缺失的教师
        existing_teachers = {t.name for t in Teacher.query.all()}
        for teacher_name in plan_teachers:
            if teacher_name not in existing_teachers:
                teacher = Teacher(
                    name=teacher_name,
                    email=f'{teacher_name.lower().replace(" ", "")}@example.com',
                    phone='待更新',
                    bio=f'从排课计划自动创建的教师: {teacher_name}'
                )
                db.session.add(teacher)
                created_items['teachers'].append(teacher_name)
        
        # 创建缺失的教室
        existing_classrooms = {c.name for c in Classroom.query.all()}
        for classroom_name in plan_classrooms:
            if classroom_name not in existing_classrooms:
                classroom = Classroom(
                    name=classroom_name,
                    capacity=30,  # 默认容量
                    location=f'教学楼-{classroom_name}',
                    description=f'从排课计划自动创建的教室: {classroom_name}'
                )
                db.session.add(classroom)
                created_items['classrooms'].append(classroom_name)
        
        # 创建缺失的科目
        existing_subjects = {s.name for s in Subject.query.all()}
        for subject_name in plan_subjects:
            if subject_name not in existing_subjects:
                subject = Subject(
                    name=subject_name,
                    description=f'从排课计划自动创建的科目: {subject_name}'
                )
                db.session.add(subject)
                created_items['subjects'].append(subject_name)
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'成功创建 {len(created_items["teachers"])} 个教师，{len(created_items["classrooms"])} 个教室，{len(created_items["subjects"])} 个科目',
            'created_items': created_items
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@course_plan_bp.route('/analytics')
def analytics_page():
    """排课分析页面"""
    return render_template('course_plan_analytics.html')
