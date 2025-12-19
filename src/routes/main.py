from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app, jsonify, send_file
from flask_login import login_required, current_user
from extensions import db
from models import Teacher, Student, Classroom, Schedule, RepeatRule, Subject, TeacherAvailability, ClassSession, ClassSessionStudent
from datetime import datetime, timedelta, time, date
from services import ScheduleService
from services.excel_export_service import export_teacher_schedule_excel, export_master_timetable_excel
import logging
import csv
import io
from urllib.request import urlopen
from urllib.error import URLError
from functools import wraps

logger = logging.getLogger(__name__)

main_bp = Blueprint('main', __name__)
api_bp = Blueprint('api', __name__, url_prefix='/api')

# 管理员验证装饰器
def admin_required(f):
    """管理员权限验证装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # 检查是否已通过管理员验证
        if not session.get('admin_verified'):
            return redirect(url_for('main.admin_login', next=request.url))
        
        # 检查会话是否过期
        login_time = session.get('admin_login_time')
        if login_time:
            try:
                # Python 3.6兼容性：使用strptime代替fromisoformat
                if isinstance(login_time, str):
                    login_datetime = datetime.strptime(login_time, '%Y-%m-%dT%H:%M:%S.%f')
                else:
                    login_datetime = login_time
                timeout = current_app.config.get('ADMIN_SESSION_TIMEOUT', 7200)
                if (datetime.now() - login_datetime).total_seconds() > timeout:
                    session.pop('admin_verified', None)
                    session.pop('admin_login_time', None)
                    flash('管理员会话已过期，请重新验证', 'warning')
                    return redirect(url_for('main.admin_login', next=request.url))
            except (ValueError, TypeError):
                # 如果时间格式有问题，清除会话
                session.pop('admin_verified', None)
                session.pop('admin_login_time', None)
                flash('会话数据异常，请重新验证', 'warning')
                return redirect(url_for('main.admin_login', next=request.url))
        
        return f(*args, **kwargs)
    return decorated_function

@main_bp.route('/')
def index():
    return render_template('index.html')

@main_bp.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """管理员验证页面"""
    if request.method == 'POST':
        password = request.form.get('password', '').strip()
        admin_password = current_app.config.get('ADMIN_PASSWORD', 'admin123')
        
        if password == admin_password:
            session['admin_verified'] = True
            # Python 3.6兼容性：使用strftime代替isoformat
            session['admin_login_time'] = datetime.now().strftime('%Y-%m-%dT%H:%M:%S.%f')
            flash('管理员验证成功！', 'success')
            
            # 重定向到原来要访问的页面
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('main.list_students'))
        else:
            flash('管理员密码错误！', 'danger')
    
    return render_template('admin_login.html')

@main_bp.route('/admin/logout')
def admin_logout():
    """管理员登出"""
    session.pop('admin_verified', None)
    session.pop('admin_login_time', None)
    flash('已退出管理员模式', 'info')
    return redirect(url_for('main.list_students'))

@main_bp.route('/health')
def health_check():
    """Health check endpoint for monitoring system status"""
    try:
        # Test database connection
        from sqlalchemy import text
        db.session.execute(text('SELECT 1'))
        
        # Check if key tables exist and have data
        teacher_count = Teacher.query.count()
        student_count = Student.query.count()
        classroom_count = Classroom.query.count()
        schedule_count = Schedule.query.count()
        
        return {
            'status': 'healthy',
            'database': 'connected',
            'tables': {
                'teachers': teacher_count,
                'students': student_count,
                'classrooms': classroom_count,
                'schedules': schedule_count
            },
            'timestamp': datetime.now().isoformat()
        }
    except Exception as e:
        return {
            'status': 'unhealthy',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }, 500

@main_bp.route('/test-auth')
@login_required
def test_auth():
    """Simple route for testing authentication - returns plain text"""
    return "Authentication successful"

@main_bp.route('/teachers')
@login_required
def list_teachers():
    try:
        teachers = Teacher.query.all()
        # Calculate current week range
        today = datetime.today()
        start_of_week = today - timedelta(days=today.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        # For each teacher, compute availability and next/most-recent schedule around now
        now = datetime.now()
        for teacher in teachers:
            teacher.current_week_availabilities = teacher.availabilities
            # 优先显示“即将到来”的下一节课；若无，则显示最近的一节已上课程
            upcoming = Schedule.query \
                .filter(
                    Schedule.teacher_id == teacher.id,
                    Schedule.start_time >= now
                ) \
                .order_by(Schedule.start_time.asc()) \
                .first()
            if upcoming is not None:
                teacher.recent_schedule = upcoming
            else:
                recent_past = Schedule.query \
                    .filter(
                        Schedule.teacher_id == teacher.id,
                        Schedule.start_time < now
                    ) \
                    .order_by(Schedule.start_time.desc()) \
                    .first()
                teacher.recent_schedule = recent_past
        return render_template('teachers.html', teachers=teachers)
    except Exception as e:
        flash(f'加载教师列表失败：{str(e)}', 'danger')
        return render_template('teachers.html', teachers=[])

@main_bp.route('/teacher/<int:teacher_id>/schedule')
@login_required
def teacher_schedule(teacher_id):
    from calendar import week as cal_week
    teacher = Teacher.query.get_or_404(teacher_id)
    availabilities = TeacherAvailability.query.filter_by(teacher_id=teacher_id).all()

    # --- Week selection logic ---
    week_str = request.args.get('week')
    if week_str:
        # week_str is like '2025-07-14' or '2025-W28'
        try:
            if 'W' in week_str:
                # HTML week input: '2025-W28'
                year, weeknum = week_str.split('-W')
                weeknum = int(weeknum)
                year = int(year)
                # Monday of the selected week
                start_of_week = datetime.strptime(f'{year}-W{weeknum}-1', "%Y-W%W-%w")
            else:
                # Fallback: treat as date string
                start_of_week = datetime.strptime(week_str, "%Y-%m-%d")
                start_of_week = start_of_week - timedelta(days=start_of_week.weekday())
        except (ValueError, TypeError) as e:
            logger.warning(f"Invalid week format: {week_str}, error: {str(e)}")
            start_of_week = datetime.today() - timedelta(days=datetime.today().weekday())
    else:
        start_of_week = datetime.today() - timedelta(days=datetime.today().weekday())
    end_of_week = start_of_week + timedelta(days=7)

    # For display
    selected_week = start_of_week.strftime('%Y-W%W')
    selected_week_display = f"{start_of_week.strftime('%Y-%m-%d')} ~ {(start_of_week + timedelta(days=6)).strftime('%Y-%m-%d')}"
    # Provide helpers for UI navigation
    prev_week = (start_of_week - timedelta(days=7)).strftime('%Y-W%W')
    next_week = (start_of_week + timedelta(days=7)).strftime('%Y-W%W')
    current_week_start_date = start_of_week.strftime('%Y-%m-%d')

    # Query schedules for this teacher and week
    all_schedules = Schedule.query.filter(
        Schedule.teacher_id == teacher_id,
        Schedule.start_time >= start_of_week,
        Schedule.start_time < end_of_week
    ).all()
    
    # 聚合同一课程的多个学生
    grouped_schedules = {}
    for s in all_schedules:
        group_key = (s.teacher_id, s.classroom_id, s.start_time, s.end_time, s.subject_id)
        
        if group_key not in grouped_schedules:
            grouped_schedules[group_key] = {
                'schedule': s,
                'students': []
            }
        
        if s.student:
            grouped_schedules[group_key]['students'].append(s.student)
    
    # 转换为列表并添加学生信息
    schedules = []
    for group_data in grouped_schedules.values():
        schedule = group_data['schedule']
        schedule.grouped_students = group_data['students']
        schedules.append(schedule)

    # Generate time slots with start and end times (7:00-21:00)
    time_slots = []
    current_dt = datetime.combine(date.today(), time(7, 0))
    end_dt = datetime.combine(date.today(), time(21, 0))
    while current_dt < end_dt:
        slot_end_dt = current_dt + timedelta(minutes=30)
        time_slots.append({'start': current_dt.time(), 'end': slot_end_dt.time()})
        current_dt = slot_end_dt

    # 生成当周的日期和星期
    days = []
    for i in range(7):
        current_day = start_of_week + timedelta(days=i)
        days.append({
            'name': ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'][i],
            'date_obj': current_day,
            'date_str': current_day.strftime('%m/%d')
        })

    # Group schedules by (day_index, slot) to avoid duplicates
    unique_schedules = []
    seen = set()
    for schedule in schedules:
        for slot in time_slots:
            # If the schedule overlaps with this slot
            if schedule.start_time.time() < slot['end'] and schedule.end_time.time() > slot['start']:
                key = (schedule.id, slot['start'], schedule.start_time.weekday())
                if key not in seen:
                    unique_schedules.append(schedule)
                    seen.add(key)
                break

    return render_template('teacher_schedule.html',
                          teacher=teacher,
                          schedules=unique_schedules,
                          availabilities=availabilities,
                          time_slots=time_slots,
                          days=days,
                          selected_week=selected_week,
                           selected_week_display=selected_week_display,
                           prev_week=prev_week,
                           next_week=next_week,
                           current_week_start_date=current_week_start_date)

@main_bp.route('/teacher/<int:teacher_id>/schedule/export')
@login_required
def export_teacher_schedule(teacher_id):
    """导出教师课表为Excel文件"""
    try:
        teacher = Teacher.query.get_or_404(teacher_id)
        
        # 获取周信息，与teacher_schedule路由保持一致
        week_str = request.args.get('week')
        if week_str:
            try:
                if 'W' in week_str:
                    # HTML week input: '2025-W28'
                    year, weeknum = week_str.split('-W')
                    weeknum = int(weeknum)
                    year = int(year)
                    start_of_week = datetime.strptime(f'{year}-W{weeknum}-1', "%Y-W%W-%w")
                else:
                    # Fallback: treat as date string
                    start_of_week = datetime.strptime(week_str, "%Y-%m-%d")
                    start_of_week = start_of_week - timedelta(days=start_of_week.weekday())
            except (ValueError, TypeError) as e:
                logger.warning(f"Invalid week format: {week_str}, error: {str(e)}")
                start_of_week = datetime.today() - timedelta(days=datetime.today().weekday())
        else:
            start_of_week = datetime.today() - timedelta(days=datetime.today().weekday())
        
        end_of_week = start_of_week + timedelta(days=7)
        
        # 查询该周的课程安排
        all_schedules = Schedule.query.filter(
            Schedule.teacher_id == teacher_id,
            Schedule.start_time >= start_of_week,
            Schedule.start_time < end_of_week
        ).all()
        
        # 聚合同一课程的多个学生（复用teacher_schedule的逻辑）
        grouped_schedules = {}
        for s in all_schedules:
            group_key = (s.teacher_id, s.classroom_id, s.start_time, s.end_time, s.subject_id)
            
            if group_key not in grouped_schedules:
                grouped_schedules[group_key] = {
                    'schedule': s,
                    'students': []
                }
            
            if s.student:
                grouped_schedules[group_key]['students'].append(s.student)
        
        # 为每个分组创建一个代表性的schedule对象
        final_schedules = []
        for group_data in grouped_schedules.values():
            schedule = group_data['schedule']
            schedule.grouped_students = group_data['students']  # 添加学生组信息
            final_schedules.append(schedule)
        
        # 导出Excel
        excel_buffer = export_teacher_schedule_excel(teacher, final_schedules, start_of_week)
        
        # 生成文件名
        week_end = start_of_week + timedelta(days=6)
        filename = f"{teacher.name}_课表_{start_of_week.strftime('%Y%m%d')}_{week_end.strftime('%Y%m%d')}.xlsx"
        
        logger.info(f"导出教师{teacher.name}的课表，文件名: {filename}")
        
        return send_file(
            excel_buffer,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        logger.error(f"导出教师课表失败: {str(e)}")
        flash(f'导出失败: {str(e)}', 'danger')
        return redirect(url_for('main.teacher_schedule', teacher_id=teacher_id))

@main_bp.route('/teacher/<int:teacher_id>/availability', methods=['GET', 'POST'])
@login_required
def manage_teacher_availability(teacher_id):
    teacher = Teacher.query.get_or_404(teacher_id)
    subjects = Subject.query.all()
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'quick_setup':
            # 快速设置工作日
            workday_start = request.form.get('workday_start')
            workday_end = request.form.get('workday_end')
            weekend_start = request.form.get('weekend_start')
            weekend_end = request.form.get('weekend_end')
            quick_subjects = request.form.getlist('quick_subjects[]')
            
            try:
                # 设置工作日 (周一到周五)
                for day in range(5):
                    # 删除现有的可用性记录
                    existing = TeacherAvailability.query.filter_by(
                        teacher_id=teacher_id, day_of_week=day
                    ).first()
                    if existing:
                        db.session.delete(existing)
                    
                    # 创建新的可用性记录
                    new_availability = TeacherAvailability(
                        teacher_id=teacher_id,
                        day_of_week=day,
                        start_time=datetime.strptime(workday_start, '%H:%M').time(),
                        end_time=datetime.strptime(workday_end, '%H:%M').time(),
                        status='active'
                    )
                    db.session.add(new_availability)
                
                # 设置周末 (周六和周日)
                for day in range(5, 7):
                    existing = TeacherAvailability.query.filter_by(
                        teacher_id=teacher_id, day_of_week=day
                    ).first()
                    if existing:
                        db.session.delete(existing)
                    
                    new_availability = TeacherAvailability(
                        teacher_id=teacher_id,
                        day_of_week=day,
                        start_time=datetime.strptime(weekend_start, '%H:%M').time(),
                        end_time=datetime.strptime(weekend_end, '%H:%M').time(),
                        status='active'
                    )
                    db.session.add(new_availability)
                
                # 添加科目关联
                for availability in TeacherAvailability.query.filter_by(teacher_id=teacher_id).all():
                    for subject_id in quick_subjects:
                        subject = db.session.get(Subject, subject_id)
                        if subject:
                            availability.subjects.append(subject)
                
                db.session.commit()
                flash('工作日设置成功！', 'success')
                
            except Exception as e:
                db.session.rollback()
                flash(f'设置失败：{str(e)}', 'danger')
            
            return redirect(url_for('main.manage_teacher_availability', teacher_id=teacher_id))
        
        elif action == 'edit_day':
            # 编辑单天的可用性
            day_of_week = int(request.form.get('day_of_week'))
            start_time_str = request.form.get('start_time')
            end_time_str = request.form.get('end_time')
            status = request.form.get('status')
            subject_ids = request.form.getlist('subjects[]')
            notes = request.form.get('notes')
            
            try:
                start_time = datetime.strptime(start_time_str, '%H:%M').time()
                end_time = datetime.strptime(end_time_str, '%H:%M').time()
            except ValueError:
                flash('时间格式不正确！', 'danger')
                return redirect(url_for('main.manage_teacher_availability', teacher_id=teacher_id))
            
            if start_time >= end_time:
                flash('结束时间必须晚于开始时间！', 'danger')
                return redirect(url_for('main.manage_teacher_availability', teacher_id=teacher_id))
            
            # 查找或创建可用性记录
            availability = TeacherAvailability.query.filter_by(
                teacher_id=teacher_id, day_of_week=day_of_week
            ).first()
            
            if availability:
                # 更新现有记录
                availability.start_time = start_time
                availability.end_time = end_time
                availability.status = status
                availability.notes = notes
                availability.subjects.clear()
            else:
                # 创建新记录
                availability = TeacherAvailability(
                    teacher_id=teacher_id,
                    day_of_week=day_of_week,
                    start_time=start_time,
                    end_time=end_time,
                    status=status,
                    notes=notes
                )
                db.session.add(availability)
            
            # 添加科目关联
            for subject_id in subject_ids:
                subject = db.session.get(Subject, subject_id)
                if subject:
                    availability.subjects.append(subject)
            
            try:
                db.session.commit()
                flash('工作时间更新成功！', 'success')
            except Exception as e:
                db.session.rollback()
                flash(f'更新失败：{str(e)}', 'danger')
            
            return redirect(url_for('main.manage_teacher_availability', teacher_id=teacher_id))

    return render_template('manage_teacher_availability.html', 
                         teacher=teacher, 
                         subjects=subjects)

@main_bp.route('/delete_availability/<int:availability_id>', methods=['POST'])
@login_required
def delete_availability(availability_id):
    availability = TeacherAvailability.query.get_or_404(availability_id)
    teacher_id = availability.teacher_id
    db.session.delete(availability)
    db.session.commit()
    flash('空闲时间删除成功！', 'success')
    return redirect(url_for('main.manage_teacher_availability', teacher_id=teacher_id))

@main_bp.route('/add_teacher', methods=['GET', 'POST'])
@login_required
def add_teacher():
    if request.method == 'POST':
        try:
            # 基本信息
            name = request.form.get('name', '').strip()
            if not name:
                flash('教师姓名不能为空！', 'danger')
                return render_template('add_teacher.html')
            
            # 创建新教师
            new_teacher = Teacher(name=name)
            
            # 联系信息
            phone = request.form.get('phone', '').strip()
            if phone:
                # 验证香港手机号码格式：8位数字，以5、6、9开头
                import re
                if not re.match(r'^[569]\d{7}$', phone):
                    flash('请输入有效的香港手机号码 (8位数字，以5、6、9开头)', 'danger')
                    subjects = Subject.query.all()
                    return render_template('add_teacher.html', subjects=subjects)
                new_teacher.phone = phone
            else:
                new_teacher.phone = None
            
            new_teacher.email = request.form.get('email', '').strip() or None
            new_teacher.wechat = request.form.get('wechat', '').strip() or None
            
            # 专长科目
            specialties = request.form.getlist('specialties')
            if specialties:
                import json
                new_teacher.specialties = json.dumps(specialties)
            
            # 工作状态
            new_teacher.status = request.form.get('status', 'active')
            start_date_str = request.form.get('start_date', '').strip()
            if start_date_str:
                from datetime import datetime
                new_teacher.start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            
            db.session.add(new_teacher)
            db.session.commit()
            flash('教师添加成功！', 'success')
            return redirect(url_for('main.list_teachers'))
            
        except ValueError as e:
            flash(f'数据格式错误：{str(e)}', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'添加失败：{str(e)}', 'danger')
    
    # 获取所有科目用于选择
    subjects = Subject.query.all()
    return render_template('add_teacher.html', subjects=subjects)

@main_bp.route('/edit_teacher/<int:teacher_id>', methods=['GET', 'POST'])
@login_required
def edit_teacher(teacher_id):
    teacher = Teacher.query.get_or_404(teacher_id)
    
    if request.method == 'POST':
        try:
            # 基本信息
            name = request.form.get('name', '').strip()
            if not name:
                flash('教师姓名不能为空！', 'danger')
                subjects = Subject.query.all()
                return render_template('edit_teacher.html', teacher=teacher, subjects=subjects)
            
            teacher.name = name
            
            # 联系信息
            phone = request.form.get('phone', '').strip()
            if phone:
                # 验证香港手机号码格式：8位数字，以5、6、9开头
                import re
                if not re.match(r'^[569]\d{7}$', phone):
                    flash('请输入有效的香港手机号码 (8位数字，以5、6、9开头)', 'danger')
                    subjects = Subject.query.all()
                    return render_template('edit_teacher.html', teacher=teacher, subjects=subjects)
                teacher.phone = phone
            else:
                teacher.phone = None
            
            teacher.email = request.form.get('email', '').strip() or None
            teacher.wechat = request.form.get('wechat', '').strip() or None
            
            # 专长科目
            specialties = request.form.getlist('specialties')
            if specialties:
                import json
                teacher.specialties = json.dumps(specialties)
            else:
                teacher.specialties = None
            
            # 工作状态
            teacher.status = request.form.get('status', 'active')
            start_date_str = request.form.get('start_date', '').strip()
            if start_date_str:
                from datetime import datetime
                teacher.start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            else:
                teacher.start_date = None
            
            db.session.commit()
            flash('教师信息更新成功！', 'success')
            return redirect(url_for('main.list_teachers'))
            
        except ValueError as e:
            flash(f'数据格式错误：{str(e)}', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'更新失败：{str(e)}', 'danger')
    
    # 获取所有科目用于选择
    subjects = Subject.query.all()
    return render_template('edit_teacher.html', teacher=teacher, subjects=subjects)

@main_bp.route('/delete_teacher/<int:teacher_id>', methods=['POST'])
@login_required
def delete_teacher(teacher_id):
    teacher = Teacher.query.get_or_404(teacher_id)
    
    # Delete all schedules associated with this teacher first
    Schedule.query.filter_by(teacher_id=teacher_id).delete()
    
    db.session.delete(teacher)
    db.session.commit()
    flash('教师删除成功！', 'success')
    return redirect(url_for('main.list_teachers'))

@main_bp.route('/students')
@login_required
def list_students():
    try:
        students = Student.query.all()
        return render_template('students.html', students=students)
    except Exception as e:
        flash(f'加载学生列表失败：{str(e)}', 'danger')
        return render_template('students.html', students=[])

@main_bp.route('/students/import', methods=['GET', 'POST'])
@login_required
def import_students_from_csv():
    """导入学生报读资料（CSV）
    支持从网络 CSV 链接或上传本地 CSV；识别常见中文列名，并创建/更新学生。
    """
    preview_rows = []
    import_result = None
    error_message = None

    def norm(s: str) -> str:
        return (s or '').strip().lower()

    def pick(row: dict, keys):
        for k in keys:
            v = row.get(k)
            if v:
                return v.strip()
        return None

    if request.method == 'POST':
        try:
            source = request.form.get('source', 'upload')
            csv_text = None
            if source == 'url':
                csv_url = request.form.get('csv_url', '').strip()
                if not csv_url:
                    raise ValueError('請輸入 CSV 連結')
                with urlopen(csv_url) as resp:
                    raw = resp.read()
                try:
                    csv_text = raw.decode('utf-8')
                except UnicodeDecodeError:
                    csv_text = raw.decode('gbk', errors='ignore')
            else:
                file = request.files.get('csv_file')
                if not file or file.filename == '':
                    raise ValueError('請選擇 CSV 檔案上傳')
                raw = file.read()
                try:
                    csv_text = raw.decode('utf-8')
                except UnicodeDecodeError:
                    csv_text = raw.decode('gbk', errors='ignore')

            # Parse CSV into normalized dict rows
            reader = csv.DictReader(io.StringIO(csv_text))
            rows = []
            for r in reader:
                rows.append({norm(k): (v.strip() if isinstance(v, str) else v) for k, v in r.items()})

            preview_rows = rows[:20]

            if request.form.get('action') == 'import':
                created = 0
                updated = 0
                for row in rows:
                    name = pick(row, ['姓名', '學生姓名', '学生姓名', 'name'])
                    if not name:
                        continue
                    contact = pick(row, ['電話', '电话', '手機', '手机', '聯絡方式', '联系', 'wechat', '微信', 'contact'])
                    grade = pick(row, ['年級', '年级', 'grade'])
                    school = pick(row, ['學校', '学校', 'school'])

                    existing = None
                    if contact:
                        existing = Student.query.filter_by(name=name, contact=contact).first()
                    if not existing:
                        existing = Student.query.filter_by(name=name).first()

                    if existing:
                        changed = False
                        if not existing.contact and contact:
                            existing.contact = contact; changed = True
                        if not existing.grade_level and grade:
                            existing.grade_level = grade; changed = True
                        if not existing.school and school:
                            existing.school = school; changed = True
                        if changed:
                            updated += 1
                    else:
                        db.session.add(Student(name=name, grade=grade, school=school, contact=contact))
                        created += 1
                try:
                    db.session.commit()
                    import_result = {'created': created, 'updated': updated}
                except Exception as e:
                    db.session.rollback()
                    error_message = f'導入失敗：{str(e)}'
        except URLError as e:
            error_message = f'無法下載 CSV：{str(e)}'
        except ValueError as e:
            error_message = str(e)
        except Exception as e:
            error_message = f'解析失敗：{str(e)}'

    return render_template('import_students.html',
                           preview_rows=preview_rows,
                           import_result=import_result,
                           error_message=error_message)

@main_bp.route('/students/export')
@login_required
def export_students():
    """Export students to CSV"""
    import csv
    from io import StringIO
    from flask import make_response
    
    students = Student.query.all()
    
    # Create CSV content
    output = StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow(['ID', '姓名', '年級', '學校', '聯絡方式', '課程數量'])
    
    # Write data
    for student in students:
        schedule_count = len(student.schedules)
        writer.writerow([
            student.id,
            student.name,
            student.grade_level or '',
            student.school or '',
            student.contact or '',
            schedule_count
        ])
    
    # Create response
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = 'attachment; filename=students_export.csv'
    
    return response

@main_bp.route('/add_student', methods=['GET', 'POST'])
@login_required
def add_student():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('學生姓名不能為空！', 'danger')
            return render_template('add_student.html')
        
        grade_level = request.form.get('grade_level', '').strip() or None
        school = request.form.get('school', '').strip() or None
        contact = request.form.get('contact', '').strip() or None

        # 验证年级值是否为标准值
        if grade_level:
            from config import config_by_name
            valid_grades = [choice[0] for choice in config_by_name['development'].GRADE_LEVELS]
            if grade_level not in valid_grades:
                flash(f'年级 "{grade_level}" 不是有效的标准值。有效值：{", ".join(valid_grades)}', 'danger')
                return render_template('add_student.html')

        new_student = Student(
            name=name,
            grade_level=grade_level,
            school=school,
            contact=contact
        )
        db.session.add(new_student)
        db.session.commit()
        flash('學生添加成功！', 'success')
        return redirect(url_for('main.list_students'))
    return render_template('add_student.html')

@main_bp.route('/edit_student/<int:student_id>', methods=['GET', 'POST'])
@login_required
def edit_student(student_id):
    student = Student.query.get_or_404(student_id)
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('學生姓名不能為空！', 'danger')
            return render_template('edit_student.html', student=student)
        
        student.name = name
        grade_level = request.form.get('grade_level', '').strip() or None

        # 验证年级值是否为标准值
        if grade_level:
            from config import config_by_name
            valid_grades = [choice[0] for choice in config_by_name['development'].GRADE_LEVELS]
            if grade_level not in valid_grades:
                flash(f'年级 "{grade_level}" 不是有效的标准值。有效值：{", ".join(valid_grades)}', 'danger')
                return render_template('edit_student.html', student=student)

        student.grade_level = grade_level
        student.school = request.form.get('school', '').strip() or None
        student.contact = request.form.get('contact', '').strip() or None

        db.session.commit()
        flash('學生信息更新成功！', 'success')
        return redirect(url_for('main.list_students'))
    return render_template('edit_student.html', student=student)

@main_bp.route('/delete_student/<int:student_id>', methods=['POST'])
@login_required
def delete_student(student_id):
    student = Student.query.get_or_404(student_id)
    student_name = student.name
    
    # Count schedules before deletion
    schedule_count = Schedule.query.filter_by(student_id=student_id).count()
    
    # Delete all schedules associated with this student first
    Schedule.query.filter_by(student_id=student_id).delete()
    db.session.delete(student)
    db.session.commit()
    
    if schedule_count > 0:
        flash(f'學生 {student_name} 及其 {schedule_count} 個課程已成功刪除！', 'success')
    else:
        flash(f'學生 {student_name} 已成功刪除！', 'success')
    
    return redirect(url_for('main.list_students'))

@main_bp.route('/student/<int:student_id>/schedule')
@login_required
def student_schedule(student_id):
    student = Student.query.get_or_404(student_id)
    schedules = Schedule.query.filter_by(student_id=student_id).all()
    return render_template('student_schedule.html', student=student, schedules=schedules)

# 课时额度管理路由
@main_bp.route('/student/<int:student_id>/quota', methods=['GET', 'POST'])
@login_required
@admin_required
def manage_student_quota(student_id):
    """管理学生课时额度"""
    student = Student.query.get_or_404(student_id)
    
    if request.method == 'POST':
        try:
            new_quota = int(request.form.get('total_quota', 0))
            notes = request.form.get('notes', '').strip()
            
            if new_quota < 0:
                flash('课时额度不能为负数！', 'danger')
                return render_template('manage_quota.html', student=student)
            
            # 记录操作历史
            old_quota = student.total_quota or 0
            username = current_user.username if hasattr(current_user, 'username') else 'admin'
            
            # 更新课时额度
            student.update_quota(new_quota, notes, username)
            db.session.commit()
            
            flash(f'学生 {student.name} 的课时额度已从 {old_quota} 更新为 {new_quota}', 'success')
            return redirect(url_for('main.list_students'))
            
        except ValueError:
            flash('请输入有效的课时数量！', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'更新失败：{str(e)}', 'danger')
    
    return render_template('manage_quota.html', student=student)

@main_bp.route('/student/<int:student_id>/quota/history')
@login_required
@admin_required
def student_quota_history(student_id):
    """查看学生课时使用历史"""
    student = Student.query.get_or_404(student_id)
    # 获取学生的所有课程记录
    schedules = Schedule.query.filter_by(student_id=student_id).order_by(Schedule.start_time.desc()).all()
    return render_template('quota_history.html', student=student, schedules=schedules)

@main_bp.route('/classrooms')
@login_required
def list_classrooms():
    try:
        # 预加载以避免 N+1 查询
        classrooms = Classroom.query.all()
        
        # 获取当前时间
        now = datetime.now()
        
        # 检查每个教室当前是否有课程在进行
        classroom_status = {}
        for classroom in classrooms:
            # 查找当前时间段内的课程
            current_schedule = Schedule.query.filter(
                Schedule.classroom_id == classroom.id,
                Schedule.start_time <= now,
                Schedule.end_time > now
            ).first()
            
            classroom_status[classroom.id] = current_schedule is not None
        
        return render_template('classrooms.html', classrooms=classrooms, classroom_status=classroom_status)
    except Exception as e:
        flash(f'加载教室列表失败：{str(e)}', 'danger')
        return render_template('classrooms.html', classrooms=[], classroom_status={})

@main_bp.route('/add_classroom', methods=['GET', 'POST'])
@login_required
def add_classroom():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('教室名稱不能為空！', 'danger')
            return render_template('add_classroom.html')
        
        # Check if classroom name already exists
        existing = Classroom.query.filter_by(name=name).first()
        if existing:
            flash('教室名稱已存在！', 'danger')
            return render_template('add_classroom.html')
        
        # Create new classroom
        new_classroom = Classroom(name=name)
        
        # Optional fields
        capacity = request.form.get('capacity', '').strip()
        if capacity:
            try:
                new_classroom.capacity = int(capacity)
            except ValueError:
                flash('容量必須是數字！', 'danger')
                return render_template('add_classroom.html')
        
        new_classroom.location = request.form.get('location', '').strip() or None
        
        area = request.form.get('area', '').strip()
        if area:
            try:
                new_classroom.area = float(area)
            except ValueError:
                flash('面積必須是數字！', 'danger')
                return render_template('add_classroom.html')
        
        # Equipment checkboxes
        new_classroom.has_projector = 'has_projector' in request.form
        new_classroom.has_whiteboard = 'has_whiteboard' in request.form
        new_classroom.has_computer = 'has_computer' in request.form
        new_classroom.has_air_conditioning = 'has_air_conditioning' in request.form
        
        # Equipment list
        equipment_list = request.form.getlist('equipment[]')
        if equipment_list:
            new_classroom.equipment_list = [eq.strip() for eq in equipment_list if eq.strip()]
        
        new_classroom.status = request.form.get('status', 'active')
        new_classroom.notes = request.form.get('notes', '').strip() or None
        
        db.session.add(new_classroom)
        db.session.commit()
        flash('教室添加成功！', 'success')
        return redirect(url_for('main.list_classrooms'))
    
    return render_template('add_classroom.html')

@main_bp.route('/edit_classroom/<int:classroom_id>', methods=['GET', 'POST'])
@login_required
def edit_classroom(classroom_id):
    classroom = Classroom.query.get_or_404(classroom_id)
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('教室名稱不能為空！', 'danger')
            return render_template('edit_classroom.html', classroom=classroom)
        
        # Check if classroom name already exists (excluding current classroom)
        existing = Classroom.query.filter(
            Classroom.name == name,
            Classroom.id != classroom_id
        ).first()
        if existing:
            flash('教室名稱已存在！', 'danger')
            return render_template('edit_classroom.html', classroom=classroom)
        
        classroom.name = name
        
        # Optional fields
        capacity = request.form.get('capacity', '').strip()
        if capacity:
            try:
                classroom.capacity = int(capacity)
            except ValueError:
                flash('容量必須是數字！', 'danger')
                return render_template('edit_classroom.html', classroom=classroom)
        else:
            classroom.capacity = None

        # Default capacity (required field)
        default_capacity = request.form.get('default_capacity', '').strip()
        if default_capacity:
            try:
                classroom.default_capacity = int(default_capacity)
            except ValueError:
                flash('默認並行容量必須是數字！', 'danger')
                return render_template('edit_classroom.html', classroom=classroom)
        else:
            flash('默認並行容量不能為空！', 'danger')
            return render_template('edit_classroom.html', classroom=classroom)
        
        classroom.location = request.form.get('location', '').strip() or None
        
        area = request.form.get('area', '').strip()
        if area:
            try:
                classroom.area = float(area)
            except ValueError:
                flash('面積必須是數字！', 'danger')
                return render_template('edit_classroom.html', classroom=classroom)
        else:
            classroom.area = None
        
        # Equipment checkboxes
        classroom.has_projector = 'has_projector' in request.form
        classroom.has_whiteboard = 'has_whiteboard' in request.form
        classroom.has_computer = 'has_computer' in request.form
        classroom.has_air_conditioning = 'has_air_conditioning' in request.form
        
        # Equipment list
        equipment_list = request.form.getlist('equipment[]')
        if equipment_list:
            classroom.equipment_list = [eq.strip() for eq in equipment_list if eq.strip()]
        else:
            classroom.equipment_list = []
        
        classroom.status = request.form.get('status', 'active')
        classroom.notes = request.form.get('notes', '').strip() or None
        
        db.session.commit()
        flash('教室信息更新成功！', 'success')
        return redirect(url_for('main.list_classrooms'))
    
    return render_template('edit_classroom.html', classroom=classroom)

@main_bp.route('/classroom_capacity/<int:classroom_id>', methods=['GET'])
@login_required
def manage_classroom_capacity(classroom_id):
    """教室容量管理页面"""
    classroom = Classroom.query.get_or_404(classroom_id)
    return render_template('classroom_capacity.html', classroom=classroom)

@api_bp.route('/classroom-capacity', methods=['POST'])
@login_required
def create_classroom_capacity():
    """创建时段容量配置"""
    try:
        data = request.get_json()
        classroom_id = data.get('classroom_id')
        weekday = data.get('weekday')
        start_time = data.get('start_time')
        end_time = data.get('end_time')
        capacity = data.get('capacity')

        if not all([classroom_id, weekday is not None, start_time, end_time, capacity]):
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400

        # 验证教室存在
        classroom = Classroom.query.get(classroom_id)
        if not classroom:
            return jsonify({'success': False, 'error': '教室不存在'}), 404

        # 转换时间为分钟
        start_minute = int(start_time[:2]) * 60 + int(start_time[2:])
        end_minute = int(end_time[:2]) * 60 + int(end_time[2:])

        if start_minute >= end_minute:
            return jsonify({'success': False, 'error': '开始时间必须早于结束时间'}), 400

        # 检查是否与其他配置重叠
        from models.classroom_time_capacity import ClassroomTimeCapacity
        if ClassroomTimeCapacity.validate_no_overlap(classroom_id, int(weekday), start_minute, end_minute)[0] is False:
            return jsonify({'success': False, 'error': '该时段与其他配置重叠'}), 400

        # 创建新配置
        new_capacity = ClassroomTimeCapacity(
            classroom_id=classroom_id,
            weekday=int(weekday),
            start_minute=start_minute,
            end_minute=end_minute,
            capacity=int(capacity)
        )

        db.session.add(new_capacity)
        db.session.commit()

        return jsonify({
            'success': True,
            'capacity': {
                'id': new_capacity.id,
                'weekday': new_capacity.weekday,
                'start_time_display': new_capacity.start_time_display,
                'end_time_display': new_capacity.end_time_display,
                'capacity': new_capacity.capacity
            }
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/classroom-capacity/<int:capacity_id>', methods=['PUT', 'DELETE'])
@login_required
def manage_classroom_capacity_item(capacity_id):
    """管理单个时段容量配置"""
    try:
        from models.classroom_time_capacity import ClassroomTimeCapacity
        capacity = ClassroomTimeCapacity.query.get_or_404(capacity_id)

        if request.method == 'DELETE':
            db.session.delete(capacity)
            db.session.commit()
            return jsonify({'success': True})

        elif request.method == 'PUT':
            data = request.get_json()
            weekday = data.get('weekday')
            start_time = data.get('start_time')
            end_time = data.get('end_time')
            capacity_value = data.get('capacity')

            if not all([weekday is not None, start_time, end_time, capacity_value]):
                return jsonify({'success': False, 'error': '缺少必要参数'}), 400

            # 转换时间为分钟
            start_minute = int(start_time[:2]) * 60 + int(start_time[2:])
            end_minute = int(end_time[:2]) * 60 + int(end_time[2:])

            if start_minute >= end_minute:
                return jsonify({'success': False, 'error': '开始时间必须早于结束时间'}), 400

            # 检查是否与其他配置重叠（排除自身）
            if ClassroomTimeCapacity.validate_no_overlap(
                capacity.classroom_id, int(weekday), start_minute, end_minute, capacity_id
            )[0] is False:
                return jsonify({'success': False, 'error': '该时段与其他配置重叠'}), 400

            # 更新配置
            capacity.weekday = int(weekday)
            capacity.start_minute = start_minute
            capacity.end_minute = end_minute
            capacity.capacity = int(capacity_value)

            db.session.commit()

            return jsonify({
                'success': True,
                'capacity': {
                    'id': capacity.id,
                    'weekday': capacity.weekday,
                    'start_time_display': capacity.start_time_display,
                    'end_time_display': capacity.end_time_display,
                    'capacity': capacity.capacity
                }
            })

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@main_bp.route('/delete_classroom/<int:classroom_id>', methods=['POST'])
@login_required
def delete_classroom(classroom_id):
    classroom = Classroom.query.get_or_404(classroom_id)
    classroom_name = classroom.name
    
    # Check if classroom has any schedules
    schedule_count = Schedule.query.filter_by(classroom_id=classroom_id).count()
    if schedule_count > 0:
        flash(f'無法刪除教室 {classroom_name}，因為還有 {schedule_count} 個課程安排在使用此教室！', 'danger')
        return redirect(url_for('main.list_classrooms'))
    
    db.session.delete(classroom)
    db.session.commit()
    flash(f'教室 {classroom_name} 已成功刪除！', 'success')
    return redirect(url_for('main.list_classrooms'))

@main_bp.route('/classroom/<int:classroom_id>/schedule')
@login_required
def classroom_schedule(classroom_id):
    classroom = Classroom.query.get_or_404(classroom_id)
    
    # 获取当前选择的周 - 与主时间表逻辑一致
    week_str = request.args.get('week')
    
    if week_str:
        try:
            # 支持多种格式: '2025-W29', '2025-29-1', 或直接日期 '2025-07-21'
            if 'W' in week_str:
                # 格式: '2025-W29'
                year, week_num = week_str.split('-W')
                year = int(year)
                week_num = int(week_num)
                # 使用ISO week计算
                january_4 = datetime(year, 1, 4)
                week_1_monday = january_4 - timedelta(days=january_4.weekday())
                start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
            elif len(week_str.split('-')) == 3 and week_str.split('-')[1].isdigit():
                # 格式: '2025-29-1' (year-week-day)
                parts = week_str.split('-')
                year = int(parts[0])
                week_num = int(parts[1])
                january_4 = datetime(year, 1, 4)
                week_1_monday = january_4 - timedelta(days=january_4.weekday())
                start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
            else:
                # 直接日期格式: '2025-07-21'
                selected_date = datetime.strptime(week_str, '%Y-%m-%d')
                start_of_week = selected_date - timedelta(days=selected_date.weekday())
        except (ValueError, IndexError) as e:
            logger.warning(f"Invalid week format: {week_str}, error: {str(e)}")
            # 默认使用当前周
            now = datetime.now()
            start_of_week = now - timedelta(days=now.weekday())
    else:
        # 默认使用当前周
        now = datetime.now()
        start_of_week = now - timedelta(days=now.weekday())
        
    end_of_week = start_of_week + timedelta(days=6)
    
    # 获取该周的课程安排
    schedules = Schedule.query.filter(
        Schedule.classroom_id == classroom_id,
        Schedule.start_time >= start_of_week,
        Schedule.start_time < end_of_week + timedelta(days=1)
    ).order_by(Schedule.start_time).all()
    
    # 生成周选择列表 (例如，前后10周)
    week_dates = []
    for i in range(-10, 11):
        week_start = start_of_week + timedelta(weeks=i)
        week_end = week_start + timedelta(days=6)
        # 计算ISO周数
        iso_year, iso_week, iso_weekday = week_start.isocalendar()
        week_dates.append({
            'value': f'{iso_year}-W{iso_week:02d}',
            'text': f"{week_start.strftime('%Y年%m/%d')} - {week_end.strftime('%m/%d')}"
        })
    
    # 计算当前选择周的显示值
    current_iso_year, current_iso_week, _ = start_of_week.isocalendar()
    current_selected_week = f'{current_iso_year}-W{current_iso_week:02d}'
    
    # 调试信息：记录选择的周和课程数量
    logger.info(f"Classroom {classroom_id} schedule - Selected week: {week_str}, Start of week: {start_of_week.strftime('%Y-%m-%d')}, Schedules found: {len(schedules)}")
    
    return render_template('classroom_schedule.html', 
                          classroom=classroom, 
                          schedules=schedules,
                          week_dates=week_dates,
                          selected_week=current_selected_week)


@main_bp.route('/classroom/<int:classroom_id>/schedule/export')
@login_required
def export_classroom_schedule(classroom_id):
    """导出教室课表为Excel文件"""
    try:
        classroom = Classroom.query.get_or_404(classroom_id)
        
        # 获取周信息，与classroom_schedule路由保持一致
        week_str = request.args.get('week')
        if week_str:
            try:
                if 'W' in week_str:
                    year, week_num = week_str.split('-W')
                    year = int(year)
                    week_num = int(week_num)
                    january_4 = datetime(year, 1, 4)
                    week_1_monday = january_4 - timedelta(days=january_4.weekday())
                    start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
                elif len(week_str.split('-')) == 3 and week_str.split('-')[1].isdigit():
                    parts = week_str.split('-')
                    year = int(parts[0])
                    week_num = int(parts[1])
                    january_4 = datetime(year, 1, 4)
                    week_1_monday = january_4 - timedelta(days=january_4.weekday())
                    start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
                else:
                    selected_date = datetime.strptime(week_str, '%Y-%m-%d')
                    start_of_week = selected_date - timedelta(days=selected_date.weekday())
            except (ValueError, IndexError) as e:
                logger.warning(f"Invalid week format: {week_str}, error: {str(e)}")
                start_of_week = datetime.today() - timedelta(days=datetime.today().weekday())
        else:
            start_of_week = datetime.today() - timedelta(days=datetime.today().weekday())
        
        end_of_week = start_of_week + timedelta(days=7)
        
        all_schedules = Schedule.query.filter(
            Schedule.classroom_id == classroom_id,
            Schedule.start_time >= start_of_week,
            Schedule.start_time < end_of_week
        ).all()
        
        grouped_schedules = {}
        for s in all_schedules:
            group_key = (s.teacher_id, s.classroom_id, s.start_time, s.end_time, s.subject_id)
            
            if group_key not in grouped_schedules:
                grouped_schedules[group_key] = {
                    'schedule': s,
                    'students': []
                }
            
            if s.student:
                grouped_schedules[group_key]['students'].append(s.student)
        
        final_schedules = []
        for group_data in grouped_schedules.values():
            schedule = group_data['schedule']
            schedule.grouped_students = group_data['students']
            final_schedules.append(schedule)
        
        from services.excel_export_service import export_classroom_schedule_excel
        
        excel_buffer = export_classroom_schedule_excel(classroom, final_schedules, start_of_week)
        
        week_end = start_of_week + timedelta(days=6)
        filename = f"{classroom.name}_课表_{start_of_week.strftime('%Y%m%d')}_{week_end.strftime('%Y%m%d')}.xlsx"
        
        logger.info(f"导出教室{classroom.name}的课表，文件名: {filename}")
        
        return send_file(
            excel_buffer,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        logger.error(f"导出教室课表失败: {str(e)}")
        flash(f'导出失败: {str(e)}', 'danger')
        return redirect(url_for('main.classroom_schedule', classroom_id=classroom_id))

@main_bp.route('/classroom-availability', methods=['GET', 'POST'])
@login_required
def classroom_availability():
    """
    查询指定时间段的教室可用性
    """
    from datetime import datetime, time
    
    search_results = None
    search_datetime = None
    search_duration = None
    error_message = None
    
    if request.method == 'POST':
        try:
            # 获取表单数据
            date_str = request.form.get('date')  # 格式: 2025-07-16
            time_start_str = request.form.get('time_start')  # 格式: 15:00
            time_end_str = request.form.get('time_end')  # 格式: 17:00
            
            if not all([date_str, time_start_str, time_end_str]):
                error_message = "请填写完整的日期和时间信息"
            else:
                # 解析日期和时间
                search_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                start_time = datetime.strptime(time_start_str, '%H:%M').time()
                end_time = datetime.strptime(time_end_str, '%H:%M').time()
                
                if start_time >= end_time:
                    error_message = "开始时间必须早于结束时间"
                else:
                    # 构建搜索的时间范围
                    search_start = datetime.combine(search_date, start_time)
                    search_end = datetime.combine(search_date, end_time)
                    search_datetime = search_start
                    search_duration = (search_end - search_start).total_seconds() / 60  # 分钟
                    
                    # 获取所有教室
                    all_classrooms = Classroom.query.filter_by(status='active').all()
                    
                    # 查询在该时间段有冲突的课程安排
                    conflicting_schedules = Schedule.query.filter(
                        Schedule.start_time < search_end,
                        Schedule.end_time > search_start
                    ).all()
                    
                    # 分析教室占用情况
                    occupied_classrooms = {}
                    for schedule in conflicting_schedules:
                        if schedule.classroom_id not in occupied_classrooms:
                            occupied_classrooms[schedule.classroom_id] = []
                        occupied_classrooms[schedule.classroom_id].append(schedule)
                    
                    # 构建结果
                    search_results = {
                        'date': search_date,
                        'start_time': start_time,
                        'end_time': end_time,
                        'occupied': [],
                        'available': []
                    }
                    
                    for classroom in all_classrooms:
                        if classroom.id in occupied_classrooms:
                            # 教室被占用
                            search_results['occupied'].append({
                                'classroom': classroom,
                                'schedules': occupied_classrooms[classroom.id]
                            })
                        else:
                            # 教室空闲
                            search_results['available'].append(classroom)
                    
                    logger.info(f"Classroom availability search - Date: {search_date}, Time: {start_time}-{end_time}, Occupied: {len(search_results['occupied'])}, Available: {len(search_results['available'])}")
                    
        except ValueError as e:
            error_message = f"日期或时间格式错误：{str(e)}"
        except Exception as e:
            error_message = f"查询失败：{str(e)}"
            logger.error(f"Classroom availability search error: {str(e)}")
    
    return render_template('classroom_availability.html', 
                          search_results=search_results,
                          search_datetime=search_datetime,
                          search_duration=search_duration,
                          error_message=error_message)

@main_bp.route('/schedules')
@login_required
def list_schedules():
    # 获取所有课程并按分组聚合多学生课程
    all_schedules = Schedule.query.all()
    grouped_schedules = {}
    
    # 按教师、教室、时间、科目分组
    for s in all_schedules:
        group_key = (s.teacher_id, s.classroom_id, s.start_time, s.end_time, s.subject_id)
        
        if group_key not in grouped_schedules:
            grouped_schedules[group_key] = {
                'schedule': s,  # 使用第一个schedule作为代表
                'students': [],
                'schedule_ids': []  # 用于批量删除
            }
        
        # 添加学生到分组中
        if s.student:
            grouped_schedules[group_key]['students'].append(s.student)
        grouped_schedules[group_key]['schedule_ids'].append(s.id)
    
    # 转换为列表并添加学生信息
    schedules = []
    for group_data in grouped_schedules.values():
        schedule = group_data['schedule']
        schedule.grouped_students = group_data['students']
        schedule.grouped_schedule_ids = group_data['schedule_ids']
        schedules.append(schedule)
    
    # 按时间排序
    schedules.sort(key=lambda x: x.start_time)
    
    return render_template('schedules.html', schedules=schedules)

@main_bp.route('/delete_schedule/<int:schedule_id>', methods=['POST'])
@login_required
def delete_schedule(schedule_id):
    schedule = Schedule.query.get_or_404(schedule_id)
    
    # 收集退还信息用于通知
    refund_info = []
    if schedule.student_id:
        student = Student.query.get(schedule.student_id)
        quota_to_refund = schedule.calculate_quota_consumption()
        
        # 退还课时
        if ScheduleService.refund_quota_for_deleted_schedules([schedule]):
            refund_info.append({
                'student_name': student.name if student else f"学生ID {schedule.student_id}",
                'quota_refunded': quota_to_refund
            })
    
    # 删除课程
    db.session.delete(schedule)
    db.session.commit()
    
    # 显示通知
    if refund_info:
        for info in refund_info:
            flash(f'课程删除成功！已为学生 {info["student_name"]} 自动退还 {info["quota_refunded"]} 课时。', 'success')
    else:
        flash('课程删除成功！', 'success')
    
    return redirect(url_for('main.list_schedules'))

@main_bp.route('/master_timetable')
@login_required
def master_timetable():
    # 获取当前选择的周
    week_str = request.args.get('week')
    
    if week_str:
        try:
            # 支持多种格式: '2025-W29', '2025-29-1', 或直接日期 '2025-07-21'
            if 'W' in week_str:
                # 格式: '2025-W29'
                year, week_num = week_str.split('-W')
                year = int(year)
                week_num = int(week_num)
                # 使用ISO week计算
                january_4 = datetime(year, 1, 4)
                week_1_monday = january_4 - timedelta(days=january_4.weekday())
                start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
            elif len(week_str.split('-')) == 3 and week_str.split('-')[1].isdigit():
                # 格式: '2025-29-1' (year-week-day)
                parts = week_str.split('-')
                year = int(parts[0])
                week_num = int(parts[1])
                january_4 = datetime(year, 1, 4)
                week_1_monday = january_4 - timedelta(days=january_4.weekday())
                start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
            else:
                # 直接日期格式: '2025-07-21'
                selected_date = datetime.strptime(week_str, '%Y-%m-%d')
                start_of_week = selected_date - timedelta(days=selected_date.weekday())
        except (ValueError, IndexError) as e:
            logger.warning(f"Invalid week format: {week_str}, error: {str(e)}")
            # 默认使用当前周
            now = datetime.now()
            start_of_week = now - timedelta(days=now.weekday())
    else:
        # 默认使用当前周
        now = datetime.now()
        start_of_week = now - timedelta(days=now.weekday())
        
    end_of_week = start_of_week + timedelta(days=6)

    # 获取相关数据
    schedules = Schedule.query.filter(
        Schedule.start_time >= start_of_week,
        Schedule.start_time < end_of_week + timedelta(days=1)
    ).order_by(Schedule.start_time).all()
    
    classrooms = Classroom.query.all()

    # 生成周选择列表 (例如，前后10周)
    week_dates = []
    for i in range(-10, 11):
        week_start = start_of_week + timedelta(weeks=i)
        week_end = week_start + timedelta(days=6)
        # 计算ISO周数
        iso_year, iso_week, iso_weekday = week_start.isocalendar()
        week_dates.append({
            'value': f'{iso_year}-W{iso_week:02d}',
            'text': f"{week_start.strftime('%Y年%m/%d')} - {week_end.strftime('%m/%d')}"
        })

    # 生成当周的日期和星期
    days = []
    for i in range(7):
        current_day = start_of_week + timedelta(days=i)
        days.append({
            'name': ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'][i],
            'date_obj': current_day
        })
    
    # 调试信息：记录选择的周和日期范围
    logger.info(f"Master timetable - Selected week: {week_str}, Start of week: {start_of_week.strftime('%Y-%m-%d')}, Days: {[d['date_obj'].strftime('%Y-%m-%d') for d in days]}")

    # 生成时间槽
    time_slots = []
    current_dt = datetime.combine(date.today(), time(7, 0))
    end_dt = datetime.combine(date.today(), time(21, 0))
    while current_dt < end_dt:
        slot_end_dt = current_dt + timedelta(minutes=30)
        time_slots.append({'start': current_dt.time(), 'end': slot_end_dt.time()})
        current_dt = slot_end_dt
        
    # 构建时间表数据结构 - 聚合同一课程的多个学生
    timetable = {}
    grouped_schedules = {}
    
    # 首先按教师、教室、时间、科目分组
    for s in schedules:
        # 增加一个检查，确保课程有关联的教室
        if s.classroom_id is None:
            continue
            
        # 创建分组键：教师+教室+开始时间+结束时间+科目
        group_key = (s.teacher_id, s.classroom_id, s.start_time, s.end_time, s.subject_id)
        
        if group_key not in grouped_schedules:
            grouped_schedules[group_key] = {
                'schedule': s,  # 使用第一个schedule作为代表
                'students': []
            }
        
        # 添加学生到分组中
        if s.student:
            grouped_schedules[group_key]['students'].append(s.student)
    
    # 构建时间表
    for group_key, group_data in grouped_schedules.items():
        s = group_data['schedule']
        students = group_data['students']
        
        duration_minutes = (s.end_time - s.start_time).total_seconds() / 60
        rowspan = int(duration_minutes / 30) # 30分钟一个时间格
        
        # 记录主单元格
        key = (s.start_time.time(), s.start_time.weekday(), s.classroom_id)
        timetable[key] = {
            'schedule': s, 
            'rowspan': rowspan,
            'students': students  # 添加学生列表
        }
        
        # 标记被合并的单元格
        for i in range(1, rowspan):
            slot_time = (s.start_time + timedelta(minutes=30 * i)).time()
            merged_key = (slot_time, s.start_time.weekday(), s.classroom_id)
            timetable[merged_key] = 'filled'

    # 计算当前选择周的显示值
    current_iso_year, current_iso_week, _ = start_of_week.isocalendar()
    current_selected_week = f'{current_iso_year}-W{current_iso_week:02d}'

    return render_template('master_timetable.html',
                           timetable=timetable,
                           classrooms=classrooms,
                           time_slots=time_slots,
                           days=days,
                           week_dates=week_dates,
                           selected_week=current_selected_week)


@main_bp.route('/master_timetable/export')
@login_required
def export_master_timetable():
    """导出主时间表为Excel文件"""
    try:
        # 复用master_timetable路由的逻辑来获取数据
        week_str = request.args.get('week')
        
        if week_str:
            try:
                # 支持多种格式: '2025-W29', '2025-29-1', 或直接日期 '2025-07-21'
                if 'W' in week_str:
                    # 格式: '2025-W29'
                    year, week_num = week_str.split('-W')
                    year = int(year)
                    week_num = int(week_num)
                    # 使用ISO week计算
                    january_4 = datetime(year, 1, 4)
                    week_1_monday = january_4 - timedelta(days=january_4.weekday())
                    start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
                elif len(week_str.split('-')) == 3 and week_str.split('-')[1].isdigit():
                    # 格式: '2025-29-1' (year-week-day)
                    parts = week_str.split('-')
                    year = int(parts[0])
                    week_num = int(parts[1])
                    january_4 = datetime(year, 1, 4)
                    week_1_monday = january_4 - timedelta(days=january_4.weekday())
                    start_of_week = week_1_monday + timedelta(weeks=week_num - 1)
                else:
                    # 直接日期格式: '2025-07-21'
                    selected_date = datetime.strptime(week_str, '%Y-%m-%d')
                    start_of_week = selected_date - timedelta(days=selected_date.weekday())
            except (ValueError, IndexError) as e:
                logger.warning(f"Invalid week format: {week_str}, error: {str(e)}")
                # 默认使用当前周
                now = datetime.now()
                start_of_week = now - timedelta(days=now.weekday())
        else:
            # 默认使用当前周
            now = datetime.now()
            start_of_week = now - timedelta(days=now.weekday())
            
        end_of_week = start_of_week + timedelta(days=6)

        # 获取相关数据
        schedules = Schedule.query.filter(
            Schedule.start_time >= start_of_week,
            Schedule.start_time < end_of_week + timedelta(days=1)
        ).order_by(Schedule.start_time).all()
        
        classrooms = Classroom.query.all()

        # 构建时间表数据结构 - 聚合同一课程的多个学生（复用master_timetable的逻辑）
        timetable = {}
        grouped_schedules = {}
        
        # 首先按教师、教室、时间、科目分组
        for s in schedules:
            # 增加一个检查，确保课程有关联的教室
            if s.classroom_id is None:
                continue
                
            # 创建分组键：教师+教室+开始时间+结束时间+科目
            group_key = (s.teacher_id, s.classroom_id, s.start_time, s.end_time, s.subject_id)
            
            if group_key not in grouped_schedules:
                grouped_schedules[group_key] = {
                    'schedule': s,  # 使用第一个schedule作为代表
                    'students': []
                }
            
            # 添加学生到分组中
            if s.student:
                grouped_schedules[group_key]['students'].append(s.student)
        
        # 构建时间表
        for group_key, group_data in grouped_schedules.items():
            s = group_data['schedule']
            students = group_data['students']
            
            duration_minutes = (s.end_time - s.start_time).total_seconds() / 60
            rowspan = int(duration_minutes / 30) # 30分钟一个时间格
            
            # 记录主单元格
            key = (s.start_time.time(), s.start_time.weekday(), s.classroom_id)
            timetable[key] = {
                'schedule': s, 
                'rowspan': rowspan,
                'students': students  # 添加学生列表
            }
            
            # 标记被合并的单元格
            for i in range(1, rowspan):
                slot_time = (s.start_time + timedelta(minutes=30 * i)).time()
                merged_key = (slot_time, s.start_time.weekday(), s.classroom_id)
                timetable[merged_key] = 'filled'
        
        # 导出Excel
        excel_buffer = export_master_timetable_excel(timetable, classrooms, start_of_week)
        
        # 生成文件名
        week_end = start_of_week + timedelta(days=6)
        filename = f"主时间表_{start_of_week.strftime('%Y%m%d')}_{week_end.strftime('%Y%m%d')}.xlsx"
        
        logger.info(f"导出主时间表，文件名: {filename}")
        
        return send_file(
            excel_buffer,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        logger.error(f"导出主时间表失败: {str(e)}")
        flash(f'导出失败: {str(e)}', 'danger')
        return redirect(url_for('main.master_timetable'))


@main_bp.route('/add_schedule', methods=['GET', 'POST'])
@login_required
def add_schedule():
    from forms import ScheduleForm
    import logging
    
    # 设置详细日志
    logger = current_app.logger
    username = getattr(current_user, 'username', 'anonymous') if current_user.is_authenticated else 'anonymous'
    logger.info(f"[添加课程] 请求开始 - 方法: {request.method}, 用户: {username}")
    logger.info(f"[添加课程] 请求参数: {dict(request.args)}")
    
    try:
        teachers = Teacher.query.all()
        students = Student.query.all()
        classrooms = Classroom.query.all()
        subjects = Subject.query.all()
        
        logger.info(f"[添加课程] 数据统计 - 教师: {len(teachers)}, 学生: {len(students)}, 教室: {len(classrooms)}, 科目: {len(subjects)}")
        
        # Set choices for form fields
        form = ScheduleForm()
        form.teacher_id.choices = [(t.id, t.name) for t in teachers]
        form.student_ids.choices = [(s.id, s.name) for s in students]
        form.classroom_id.choices = [(c.id, c.name) for c in classrooms]
        form.subject_id.choices = [(s.id, s.name) for s in subjects]
        
        # 检查是否有来自课程表点击的预填参数
        prefill_data = {}
        if request.args.get('prefill') == 'true':
            prefill_data = {
                'date': request.args.get('date'),
                'start_time': request.args.get('start_time'),
                'end_time': request.args.get('end_time'),
                'classroom_id': request.args.get('classroom_id'),
                'teacher_id': request.args.get('teacher_id')
            }
            
            logger.info(f"[添加课程] 检测到预填数据: {prefill_data}")
            
            # 预填表单数据
            if prefill_data['date']:
                try:
                    start_datetime = datetime.strptime(f"{prefill_data['date']} {prefill_data['start_time']}", '%Y-%m-%d %H:%M')
                    end_datetime = datetime.strptime(f"{prefill_data['date']} {prefill_data['end_time']}", '%Y-%m-%d %H:%M')
                    form.start_time.data = start_datetime
                    form.end_time.data = end_datetime
                    logger.info(f"[添加课程] 成功预填时间: {start_datetime} - {end_datetime}")
                except Exception as e:
                    logger.error(f"[添加课程] 预填时间失败: {e}")
            
            if prefill_data['classroom_id']:
                try:
                    classroom_id = int(prefill_data['classroom_id'])
                    form.classroom_id.data = classroom_id
                    logger.info(f"[添加课程] 成功预填教室ID: {classroom_id}")
                except Exception as e:
                    logger.error(f"[添加课程] 预填教室失败: {e}")
                    
            if prefill_data['teacher_id']:
                try:
                    teacher_id = int(prefill_data['teacher_id'])
                    form.teacher_id.data = teacher_id
                    logger.info(f"[添加课程] 成功预填教师ID: {teacher_id}")
                except Exception as e:
                    logger.error(f"[添加课程] 预填教师失败: {e}")
                    
    except Exception as e:
        logger.error(f"[添加课程] 初始化失败: {str(e)}")
        flash('页面初始化失败，请稍后重试', 'danger')
        return redirect(url_for('main.index'))
    
    # 添加调试信息
    logger.info(f"[添加课程] 表单验证 - 方法: {request.method}, 有效: {form.validate_on_submit()}")
    if form.errors:
        logger.error(f"[添加课程] 表单错误: {form.errors}")
    
    if request.method == 'POST':
        logger.info(f"[添加课程] POST数据: {dict(request.form)}")
    
    if form.validate_on_submit():
        logger.info(f"[添加课程] 表单验证通过，开始处理...")
        try:
            start_time = form.start_time.data
            end_time = form.end_time.data
            
            # 记录调试信息
            logger.info(f"[添加课程] 课程数据 - 教师: {form.teacher_id.data}, "
                       f"学生: {form.student_ids.data}, "
                       f"教室: {form.classroom_id.data}, "
                       f"科目: {form.subject_id.data}, "
                       f"时间: {start_time} 到 {end_time}")
            
            if start_time >= end_time:
                flash('结束时间必须晚于开始时间！', 'danger')
                return render_template('add_schedule.html', form=form, 
                                     teachers=teachers, students=students, 
                                     classrooms=classrooms, subjects=subjects)
            
            # Handle student_ids properly
            student_ids = form.student_ids.data if form.student_ids.data else []
            is_repeating = form.is_repeating.data
            
            logger.info(f"[添加课程] 解析后的数据 - student_ids: {student_ids}, is_repeating: {is_repeating}")

            # 校验：必须至少选择一名学生
            if current_app.config.get('REQUIRE_STUDENT_FOR_SCHEDULE', True) and not student_ids:
                flash('请至少选择一名学生才能创建课程。如果学生列表为空，请先添加学生。', 'danger')
                return render_template('add_schedule.html', form=form,
                                     teachers=teachers, students=students,
                                     classrooms=classrooms, subjects=subjects)
            
            # Import ScheduleService for conflict checking
            from services.schedule_service import ScheduleService
            
            schedules_to_add = []
            
            logger.info(f"[添加课程] 开始分支判断 - is_repeating: {is_repeating}")
            
            if is_repeating:
                logger.info(f"[添加课程] 进入重复课程分支")
                repeat_days = form.repeat_days.data
                if not repeat_days:
                    flash('请选择重复日期！', 'danger')
                    return render_template('add_schedule.html', form=form, 
                                         teachers=teachers, students=students, 
                                         classrooms=classrooms, subjects=subjects)
                
                repeat_end = form.repeat_end.data
                if not repeat_end:
                    flash('请设置重复结束日期！', 'danger')
                    return render_template('add_schedule.html', form=form, 
                                         teachers=teachers, students=students, 
                                         classrooms=classrooms, subjects=subjects)
                
                # Generate all matching dates and create schedules for each student
                current_date = start_time.date()
                conflicts_found = []
                student_warnings = []
                
                while current_date <= repeat_end:
                    if current_date.weekday() in repeat_days:
                        new_start = datetime.combine(current_date, start_time.time())
                        new_end = datetime.combine(current_date, end_time.time())
                        
                        # Check for teacher and classroom conflicts (critical)
                        teacher_classroom_conflicts = ScheduleService.check_comprehensive_conflict(
                            teacher_id=form.teacher_id.data,
                            student_id=None,  # Don't check student conflicts here
                            classroom_id=form.classroom_id.data,
                            start_time=new_start,
                            end_time=new_end
                        )
                        
                        # Filter to only teacher and classroom conflicts
                        critical_conflicts = [c for c in teacher_classroom_conflicts 
                                            if c['type'] in ['teacher', 'classroom']]
                        
                        if critical_conflicts:
                            date_str = new_start.strftime('%Y-%m-%d %H:%M')
                            conflict_messages = [c['message'] for c in critical_conflicts]
                            conflicts_found.append(f"{date_str}: {'; '.join(conflict_messages)}")
                        else:
                            # Create schedule for each selected student
                            if student_ids:
                                # 先收集所有待创建的课程安排
                                temp_schedules_for_quota_check = []
                                for student_id in student_ids:
                                    temp_schedule = Schedule(
                                        start_time=new_start,
                                        end_time=new_end,
                                        subject_id=form.subject_id.data,
                                        student_id=student_id,
                                        is_trial=form.is_trial.data
                                    )
                                    temp_schedule.subject = Subject.query.get(form.subject_id.data)
                                    temp_schedules_for_quota_check.append(temp_schedule)

                                # 使用统一的服务方法校验额度
                                quota_valid, quota_details = ScheduleService.validate_quota_for_schedules(temp_schedules_for_quota_check)
                                if not quota_valid:
                                    for insufficient in quota_details['insufficient_students']:
                                        student_name = insufficient['student_name']
                                        required_quota = insufficient['required_quota']
                                        remaining_quota = insufficient['remaining_quota']
                                        date_str = new_start.strftime('%Y-%m-%d %H:%M')
                                        conflicts_found.append(f"{date_str}: {student_name} 课时额度不足（需要: {required_quota}课时，剩余: {remaining_quota}课时）")

                                # 过滤掉额度不足的学生
                                valid_student_ids = []
                                for student_id in student_ids:
                                    student_insufficient = any(
                                        ins['student_id'] == student_id
                                        for ins in quota_details['insufficient_students']
                                    )
                                    if not student_insufficient:
                                        valid_student_ids.append(student_id)

                                student_ids = valid_student_ids

                                # 为每个有效学生创建课程安排
                                for student_id in valid_student_ids:
                                    # Check for student conflicts (warning only)
                                    student_conflicts = ScheduleService.check_comprehensive_conflict(
                                        teacher_id=None,
                                        student_id=student_id,
                                        classroom_id=None,
                                        start_time=new_start,
                                        end_time=new_end
                                    )

                                    if student_conflicts:
                                        student_name = next((s.name for s in students if s.id == student_id), f"学生ID {student_id}")
                                        date_str = new_start.strftime('%Y-%m-%d %H:%M')
                                        student_warnings.append(f"{date_str}: {student_name} 已有其他课程安排")

                                    schedule = Schedule(
                                        teacher_id=form.teacher_id.data,
                                        student_id=student_id,
                                        classroom_id=form.classroom_id.data,
                                        subject_id=form.subject_id.data,
                                        start_time=new_start,
                                        end_time=new_end,
                                        is_repeating=False,
                                        is_trial=form.is_trial.data
                                    )
                                    schedules_to_add.append(schedule)
                    current_date += timedelta(days=1)
                
                # If there are critical conflicts, show them and don't proceed
                if conflicts_found:
                    flash(f'发现教师或教室冲突，无法创建课程：<br>{"<br>".join(conflicts_found)}', 'danger')
                    return render_template('add_schedule.html', form=form, 
                                         teachers=teachers, students=students, 
                                         classrooms=classrooms, subjects=subjects)
                
                # Show student warnings but continue
                if student_warnings:
                    flash(f'警告：以下学生在相应时间段已有其他课程：<br>{"<br>".join(student_warnings)}', 'warning')
            else:
                logger.info(f"[添加课程] 进入单次课程分支")
                # Check for teacher and classroom conflicts (critical)
                logger.info(f"[添加课程] 开始检查教师和教室冲突")
                teacher_classroom_conflicts = ScheduleService.check_comprehensive_conflict(
                    teacher_id=form.teacher_id.data,
                    student_id=None,  # Don't check student conflicts here
                    classroom_id=form.classroom_id.data,
                    start_time=start_time,
                    end_time=end_time
                )
                
                # Filter to only teacher and classroom conflicts
                critical_conflicts = [c for c in teacher_classroom_conflicts 
                                    if c['type'] in ['teacher', 'classroom']]
                
                logger.info(f"[添加课程] 冲突检查完成，发现 {len(critical_conflicts)} 个关键冲突")
                
                if critical_conflicts:
                    conflict_messages = [c['message'] for c in critical_conflicts]
                    flash(f'发现教师或教室冲突，无法创建课程：<br>{"<br>".join(conflict_messages)}', 'danger')
                    return render_template('add_schedule.html', form=form, 
                                         teachers=teachers, students=students, 
                                         classrooms=classrooms, subjects=subjects)
                
                student_warnings = []
                
                # Create schedule for each selected student
                logger.info(f"[添加课程] 开始为学生创建课程，学生ID列表: {student_ids}")
                if student_ids:
                    quota_insufficient_students = []
                    valid_student_ids = []
                    
                    for student_id in student_ids:
                        # 检查学生课时额度
                        student = next((s for s in students if s.id == student_id), None)
                        if student:
                            # 创建临时Schedule对象计算所需课时（不添加到会话中）
                            with db.session.no_autoflush:
                                temp_schedule = Schedule(
                                    start_time=start_time,
                                    end_time=end_time,
                                    subject_id=form.subject_id.data,
                                    is_trial=form.is_trial.data
                                )
                                # 从数据库获取Subject对象
                                temp_schedule.subject = Subject.query.get(form.subject_id.data)
                                required_quota = temp_schedule.calculate_quota_consumption()
                                
                            # 确保临时对象不被添加到会话中
                            if temp_schedule in db.session:
                                db.session.expunge(temp_schedule)
                            
                            if not student.can_schedule_lesson(required_quota):
                                # 提供更详细的信息
                                duration_hours = (end_time - start_time).total_seconds() / 3600
                                lesson_duration = temp_schedule.subject.get_lesson_duration_hours() if temp_schedule.subject else 2.0
                                quota_insufficient_students.append(
                                    f"{student.name}（课程时长: {duration_hours:.1f}小时，"
                                    f"每课时标准: {lesson_duration}小时，需要: {required_quota}课时，"
                                    f"剩余: {student.remaining_quota}课时）"
                                )
                                continue
                            else:
                                valid_student_ids.append(student_id)
                    
                    # 如果所有学生课时都不足，显示错误并阻止创建
                    if quota_insufficient_students and not valid_student_ids:
                        flash(f'所有选中的学生课时额度都不足，无法创建课程：{"、".join(quota_insufficient_students)}', 'danger')
                        return render_template('add_schedule.html', form=form,
                                             teachers=teachers, students=students,
                                             classrooms=classrooms, subjects=subjects)
                    
                    # 如果有部分学生额度不足，显示警告但继续为有效学生创建课程
                    if quota_insufficient_students:
                        flash(f'以下学生课时额度不足，已跳过：{"、".join(quota_insufficient_students)}', 'warning')
                    
                    # 只为有效学生创建课程
                    for student_id in valid_student_ids:
                        
                        # Check for student conflicts (warning only)
                        student_conflicts = ScheduleService.check_comprehensive_conflict(
                            teacher_id=None,
                            student_id=student_id,
                            classroom_id=None,
                            start_time=start_time,
                            end_time=end_time
                        )
                        
                        if student_conflicts:
                            student_name = next((s.name for s in students if s.id == student_id), f"学生ID {student_id}")
                            student_warnings.append(f"{student_name} 在该时间段已有其他课程安排")
                        
                        logger.info(f"[添加课程] 创建Schedule对象前 - 表单数据: teacher_id={form.teacher_id.data}, student_id={student_id}, classroom_id={form.classroom_id.data}, subject_id={form.subject_id.data}")
                        
                        schedule = Schedule(
                            teacher_id=form.teacher_id.data,
                            student_id=student_id,
                            classroom_id=form.classroom_id.data,
                            subject_id=form.subject_id.data,
                            start_time=start_time,
                            end_time=end_time,
                            is_repeating=False,
                            is_trial=form.is_trial.data
                        )
                        
                        logger.info(f"[添加课程] 创建Schedule对象后 - 对象属性: teacher_id={schedule.teacher_id}, student_id={schedule.student_id}, classroom_id={schedule.classroom_id}, subject_id={schedule.subject_id}")
                        schedules_to_add.append(schedule)
                
                # Show student warnings but continue
                if student_warnings:
                    flash(f'警告：{"、".join(student_warnings)}', 'warning')
            
            try:
                logger.info(f"[添加课程] 准备添加 {len(schedules_to_add)} 个课程安排到数据库")
                
                # 添加课程到数据库
                for i, s in enumerate(schedules_to_add):
                    logger.info(f"[添加课程] 添加第 {i+1} 个课程: 教师{s.teacher_id}, 学生{s.student_id}, 教室{s.classroom_id}, 时间{s.start_time}")
                    db.session.add(s)
                
                logger.info(f"[添加课程] 开始扣减学生课时额度")
                # 使用统一的服务方法扣减学生课时额度
                if not ScheduleService.apply_quota_for_schedules(schedules_to_add):
                    db.session.rollback()
                    logger.error(f"[添加课程] 课时额度扣减失败")
                    flash('课时额度扣减失败，请重试', 'danger')
                    return render_template('add_schedule.html', form=form,
                                         teachers=teachers, students=students,
                                         classrooms=classrooms, subjects=subjects)
                
                logger.info(f"[添加课程] 提交数据库事务")
                db.session.commit()
                
                # Create success message
                student_count = len(student_ids) if student_ids else 0
                schedule_count = len(schedules_to_add)
                
                logger.info(f"[添加课程] 成功创建 {schedule_count} 个课程安排，涉及 {student_count} 名学生")
                
                if student_count > 0:
                    if is_repeating:
                        success_msg = f'课程安排添加成功！为 {student_count} 名学生创建了 {schedule_count} 个课程安排。'
                        flash(success_msg, 'success')
                        logger.info(f"[添加课程] {success_msg}")
                    else:
                        success_msg = f'课程安排添加成功！为 {student_count} 名学生创建了小组课程。'
                        flash(success_msg, 'success')
                        logger.info(f"[添加课程] {success_msg}")
                else:
                    success_msg = f'课程安排添加成功！创建了 {schedule_count} 个课程时段（无指定学生）。'
                    flash(success_msg, 'success')
                    logger.info(f"[添加课程] {success_msg}")
                
                logger.info(f"[添加课程] 重定向到课程列表页面")
                return redirect(url_for('main.list_schedules'))
            except Exception as e:
                db.session.rollback()
                error_msg = f'添加失败：{str(e)}'
                logger.error(f"[添加课程] 数据库操作失败: {error_msg}")
                flash(error_msg, 'danger')
                return render_template('add_schedule.html', form=form, 
                                     teachers=teachers, students=students, 
                                     classrooms=classrooms, subjects=subjects)
        except Exception as e:
            error_msg = f'处理表单时出错：{str(e)}'
            logger.error(f"[添加课程] 表单处理失败: {error_msg}")
            flash(error_msg, 'danger')
            return render_template('add_schedule.html', form=form, 
                                 teachers=teachers, students=students, 
                                 classrooms=classrooms, subjects=subjects)
    
    # 如果表单验证失败，显示错误信息
    if request.method == 'POST' and not form.validate_on_submit():
        logger.warning(f"[添加课程] 表单验证失败，详细错误信息:")
        for field, errors in form.errors.items():
            for error in errors:
                error_msg = f'{getattr(form, field).label.text}: {error}'
                logger.warning(f"[添加课程] 字段 {field}: {error}")
                flash(error_msg, 'danger')
    
    logger.info(f"[添加课程] 渲染添加课程页面，预填数据: {prefill_data if 'prefill_data' in locals() else 'None'}")
    return render_template('add_schedule.html', form=form,
                         teachers=teachers, students=students, 
                         classrooms=classrooms, subjects=subjects,
                         prefill_data=prefill_data if 'prefill_data' in locals() else {})

# 添加自定义过滤器用于显示重复日期
@main_bp.app_template_filter('repeat_days_display')
def repeat_days_display(repeat_days):
    if not repeat_days:
        return ''
    day_names = ['一', '二', '三', '四', '五', '六', '日']
    days = [day_names[int(d)] for d in repeat_days.split(',')]
    return '、'.join(days)

# API端点：获取教师列表
@main_bp.route('/api/teachers')
@login_required
def api_teachers():
    """获取所有教师的API端点"""
    teachers = Teacher.query.filter_by(status='active').all()
    return jsonify([{
        'id': teacher.id,
        'name': teacher.name,
        'specialties': teacher.specialties
    } for teacher in teachers])

# API端点：获取科目列表
@main_bp.route('/api/subjects')
@login_required
def api_subjects():
    """获取所有科目的API端点"""
    subjects = Subject.query.all()
    return jsonify([{
        'id': subject.id,
        'name': subject.name,
        'lesson_duration_hours': subject.get_lesson_duration_hours(),
        'grade_level': subject.grade_level,
        'grade_display': subject.get_grade_display()
    } for subject in subjects])

# API端点：获取学生列表
@main_bp.route('/api/students')
@login_required
def api_students():
    """获取所有学生的API端点"""
    students = Student.query.all()
    return jsonify([{
        'id': student.id,
        'name': student.name,
        'remaining_quota': student.remaining_quota,
        'quota_status': student.quota_status
    } for student in students])

# API端点：获取教室列表
@main_bp.route('/api/classrooms')
@login_required
def api_classrooms():
    """获取所有教室的API端点"""
    classrooms = Classroom.query.filter_by(status='active').all()
    return jsonify([{
        'id': classroom.id,
        'name': classroom.name,
        'capacity': classroom.capacity
    } for classroom in classrooms])

# API端点：快速排课
@main_bp.route('/quick_schedule', methods=['POST'])
@login_required
def quick_schedule():
    """快速排课API端点"""
    try:
        # 获取表单数据
        teacher_id = request.form.get('teacher_id')
        subject_id = request.form.get('subject_id')
        classroom_id = request.form.get('classroom_id')
        date_str = request.form.get('date')
        start_time_str = request.form.get('start_time')
        end_time_str = request.form.get('end_time')
        student_ids = request.form.getlist('student_ids')
        is_repeating = request.form.get('is_repeating') == 'on'
        repeat_end_date_str = request.form.get('repeat_end_date')
        notes = request.form.get('notes', '').strip()
        
        # 验证必填字段
        if not all([teacher_id, subject_id, classroom_id, date_str, start_time_str, end_time_str]):
            return jsonify({'success': False, 'message': '请填写所有必填字段'})

        # 校验：必须至少选择一名学生
        if current_app.config.get('REQUIRE_STUDENT_FOR_SCHEDULE', True) and (not student_ids or all(not s for s in student_ids)):
            return jsonify({'success': False, 'message': '请至少选择一名学生'})
        
        # 解析日期和时间
        schedule_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        start_time = datetime.strptime(start_time_str, '%H:%M').time()
        end_time = datetime.strptime(end_time_str, '%H:%M').time()
        
        # 创建开始和结束的datetime对象
        start_datetime = datetime.combine(schedule_date, start_time)
        end_datetime = datetime.combine(schedule_date, end_time)
        
        # 验证时间逻辑
        if start_datetime >= end_datetime:
            return jsonify({'success': False, 'message': '结束时间必须晚于开始时间'})
        
        # 检查教师可用性
        weekday = schedule_date.weekday()
        teacher_available = TeacherAvailability.query.filter_by(
            teacher_id=teacher_id,
            day_of_week=weekday,
            status='active'
        ).filter(
            TeacherAvailability.start_time <= start_time,
            TeacherAvailability.end_time >= end_time
        ).first()
        
        if not teacher_available:
            return jsonify({'success': False, 'message': '教师在该时间段不可用'})
        
        # 检查教室冲突
        classroom_conflict = Schedule.query.filter(
            Schedule.classroom_id == classroom_id,
            Schedule.start_time < end_datetime,
            Schedule.end_time > start_datetime
        ).first()
        
        if classroom_conflict:
            return jsonify({'success': False, 'message': '教室在该时间段已被占用'})
        
        # 检查教师冲突
        teacher_conflict = Schedule.query.filter(
            Schedule.teacher_id == teacher_id,
            Schedule.start_time < end_datetime,
            Schedule.end_time > start_datetime
        ).first()
        
        if teacher_conflict:
            return jsonify({'success': False, 'message': '教师在该时间段已有课程安排'})
        
        # 使用统一的服务方法检查学生课时额度
        temp_schedules_for_quota_check = []
        for student_id in student_ids:
            if student_id:
                temp_schedule = Schedule(
                    start_time=start_datetime,
                    end_time=end_datetime,
                    subject_id=subject_id,
                    student_id=student_id
                )
                temp_schedule.subject = Subject.query.get(subject_id)
                temp_schedules_for_quota_check.append(temp_schedule)

        quota_valid, quota_details = ScheduleService.validate_quota_for_schedules(temp_schedules_for_quota_check)
        if not quota_valid:
            insufficient_students = quota_details['insufficient_students']
            if insufficient_students:
                student_info = insufficient_students[0]  # 只显示第一个不足的学生
                return jsonify({
                    'success': False,
                    'message': f'学生 {student_info["student_name"]} 课时额度不足（需要: {student_info["required_quota"]}课时，剩余: {student_info["remaining_quota"]}课时）'
                })
        
        schedules_to_add = []

        # 确保至少有一名学生
        valid_student_ids = [sid for sid in student_ids if sid]

        # 为每个学生创建课程安排
        for student_id in valid_student_ids:
            if student_id:
                if is_repeating and repeat_end_date_str:
                        repeat_end_date = datetime.strptime(repeat_end_date_str, '%Y-%m-%d').date()
                        
                        current_date = schedule_date
                        while current_date <= repeat_end_date:
                            if current_date.weekday() == weekday:
                                schedule_start = datetime.combine(current_date, start_time)
                                schedule_end = datetime.combine(current_date, end_time)
                                
                                new_schedule = Schedule(
                                    start_time=schedule_start,
                                    end_time=schedule_end,
                                    teacher_id=teacher_id,
                                    student_id=student_id,
                                    classroom_id=classroom_id,
                                    subject_id=subject_id,
                                    is_repeating=True,
                                    repeat_end_date=repeat_end_date,
                                    repeat_days=str(weekday),
                                    notes=notes,
                                    max_students=len(valid_student_ids),
                                    created_by=current_user.username if hasattr(current_user, 'username') else 'admin'
                                )
                                schedules_to_add.append(new_schedule)
                            
                            current_date += timedelta(days=7)
                else:
                    new_schedule = Schedule(
                            start_time=start_datetime,
                            end_time=end_datetime,
                            teacher_id=teacher_id,
                            student_id=student_id,
                            classroom_id=classroom_id,
                            subject_id=subject_id,
                            is_repeating=False,
                            notes=notes,
                            max_students=len(valid_student_ids),
                            created_by=current_user.username if hasattr(current_user, 'username') else 'admin'
                        )
                    schedules_to_add.append(new_schedule)
        
        # 添加课程到数据库
        for schedule in schedules_to_add:
            db.session.add(schedule)
        
        # 使用统一的服务方法扣减学生课时额度
        if not ScheduleService.apply_quota_for_schedules(schedules_to_add):
            db.session.rollback()
            return jsonify({'success': False, 'message': '课时额度扣减失败，请重试'})
        
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'成功创建 {len(schedules_to_add)} 个课程安排'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f'快速排课失败：{str(e)}')
        return jsonify({'success': False, 'message': f'创建失败：{str(e)}'})

# API端点：检查时间段可用性
@main_bp.route('/api/check_availability')
@login_required
def check_availability():
    """检查特定时间段的可用性"""
    teacher_id = request.args.get('teacher_id')
    classroom_id = request.args.get('classroom_id')
    date_str = request.args.get('date')
    start_time_str = request.args.get('start_time')
    end_time_str = request.args.get('end_time')
    
    if not all([date_str, start_time_str, end_time_str]):
        return jsonify({'available': False, 'message': '缺少必要参数'})
    
    try:
        schedule_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        start_time = datetime.strptime(start_time_str, '%H:%M').time()
        end_time = datetime.strptime(end_time_str, '%H:%M').time()
        
        start_datetime = datetime.combine(schedule_date, start_time)
        end_datetime = datetime.combine(schedule_date, end_time)
        
        conflicts = []
        
        # 检查教师可用性
        if teacher_id:
            weekday = schedule_date.weekday()
            teacher_available = TeacherAvailability.query.filter_by(
                teacher_id=teacher_id,
                day_of_week=weekday,
                status='active'
            ).filter(
                TeacherAvailability.start_time <= start_time,
                TeacherAvailability.end_time >= end_time
            ).first()
            
            if not teacher_available:
                conflicts.append('教师在该时间段不可用')
            
            # 检查教师冲突（只统计有学生的真实课程）
            teacher_conflict = Schedule.query.filter(
                Schedule.teacher_id == teacher_id,
                Schedule.start_time < end_datetime,
                Schedule.end_time > start_datetime,
                Schedule.student_id.isnot(None)  # 只统计有学生的课程
            ).first()

            if teacher_conflict:
                conflicts.append('教师在该时间段已有课程安排')
        
        # 检查教室冲突（只统计有学生的真实课程）
        if classroom_id:
            classroom_conflict = Schedule.query.filter(
                Schedule.classroom_id == classroom_id,
                Schedule.start_time < end_datetime,
                Schedule.end_time > start_datetime,
                Schedule.student_id.isnot(None)  # 只统计有学生的课程
            ).first()

            if classroom_conflict:
                conflicts.append('教室在该时间段已被占用')
        
        return jsonify({
            'available': len(conflicts) == 0,
            'conflicts': conflicts
        })
        
    except Exception as e:
        return jsonify({'available': False, 'message': f'检查失败：{str(e)}'})

@main_bp.route('/add_class_session', methods=['GET', 'POST'])
@login_required
def add_class_session():
    from forms import ClassSessionForm
    from services.class_session_service import ClassSessionService

    teachers = Teacher.query.all()
    students = Student.query.all()
    classrooms = Classroom.query.all()
    subjects = Subject.query.all()

    # Set choices for form fields
    form = ClassSessionForm()
    form.teacher_id.choices = [(t.id, t.name) for t in teachers]
    form.student_ids.choices = [(s.id, s.name) for s in students]
    form.classroom_id.choices = [(c.id, c.name) for c in classrooms]
    form.subject_id.choices = [(s.id, s.name) for s in subjects]

    # 检查是否有来自课程表点击的预填参数
    prefill_data = {}
    if request.args.get('prefill') == 'true':
        prefill_data = {
            'date': request.args.get('date'),
            'start_time': request.args.get('start_time'),
            'end_time': request.args.get('end_time'),
            'classroom_id': request.args.get('classroom_id'),
            'teacher_id': request.args.get('teacher_id')
        }

        # 预填表单数据
        if prefill_data['date']:
            try:
                form.start_time.data = datetime.strptime(f"{prefill_data['date']} {prefill_data['start_time']}", '%Y-%m-%d %H:%M')
                form.end_time.data = datetime.strptime(f"{prefill_data['date']} {prefill_data['end_time']}", '%Y-%m-%d %H:%M')
            except:
                pass

        if prefill_data['classroom_id']:
            try:
                form.classroom_id.data = int(prefill_data['classroom_id'])
            except:
                pass

        if prefill_data['teacher_id']:
            try:
                form.teacher_id.data = int(prefill_data['teacher_id'])
            except:
                pass

    if form.validate_on_submit():
        try:
            start_time = form.start_time.data
            end_time = form.end_time.data

            if start_time >= end_time:
                flash('结束时间必须晚于开始时间！', 'danger')
                return render_template('add_class_session.html', form=form,
                                     teachers=teachers, students=students,
                                     classrooms=classrooms, subjects=subjects)

            # 获取表单数据
            student_ids = form.student_ids.data
            is_repeating = form.is_repeating.data

            # 校验：必须至少选择一名学生
            if not student_ids:
                flash('请至少选择一名学生才能创建课程', 'danger')
                return render_template('add_class_session.html', form=form,
                                     teachers=teachers, students=students,
                                     classrooms=classrooms, subjects=subjects)

            # 准备会话数据
            session_data = {
                'teacher_id': form.teacher_id.data,
                'classroom_id': form.classroom_id.data,
                'subject_id': form.subject_id.data,
                'start_time': start_time,
                'end_time': end_time,
                'is_repeating': is_repeating,
                'repeat_end_date': form.repeat_end_date.data if is_repeating else None,
                'repeat_days': ','.join(map(str, form.repeat_days.data)) if is_repeating and form.repeat_days.data else None,
                'status': 'pending',
                'priority': form.priority.data,
                'notes': form.notes.data,
                'max_students': form.max_students.data,
                'fee': float(form.fee.data) if form.fee.data else None,
                'created_by': current_user.id if hasattr(current_user, 'id') else None
            }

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

            # 分离硬性冲突和警告
            critical_conflicts = [c for c in all_conflicts if c['type'] in ['teacher', 'classroom', 'capacity', 'availability']]
            student_warnings = [c for c in all_conflicts if c['type'] == 'student']

            # 如果有硬性冲突，阻止创建
            if critical_conflicts:
                conflict_messages = [c['message'] for c in critical_conflicts]
                flash(f'发现冲突，无法创建课程：<br>{"<br>".join(conflict_messages)}', 'danger')
                return render_template('add_class_session.html', form=form,
                                     teachers=teachers, students=students,
                                     classrooms=classrooms, subjects=subjects)

            # 显示学生警告但继续创建
            if student_warnings:
                warning_messages = [c['message'] for c in student_warnings]
                flash(f'警告：以下学生在相应时间段已有其他课程：<br>{"<br>".join(warning_messages)}', 'warning')

            # 检查学生课时额度
            quota_warnings = []
            subject = Subject.query.get(session_data['subject_id'])
            temp_session = ClassSession(
                start_time=session_data['start_time'],
                end_time=session_data['end_time'],
                subject=subject
            )
            required_quota = temp_session.calculate_quota_consumption()

            for student_id in student_ids:
                student = next((s for s in students if s.id == student_id), None)
                if student and not student.can_schedule_lesson(required_quota):
                    quota_warnings.append(f"{student.name} 课时额度不足（需要: {required_quota}课时，剩余: {student.remaining_quota}课时）")

            if quota_warnings:
                flash(f'警告：{"<br>".join(quota_warnings)}', 'warning')

            # 创建会话和学生关联
            new_session, error = ClassSessionService.create_session_with_students(session_data, student_ids)
            if error:
                flash(f'创建课程失败：{error}', 'danger')
                return render_template('add_class_session.html', form=form,
                                     teachers=teachers, students=students,
                                     classrooms=classrooms, subjects=subjects)

            flash(f'课程会话创建成功！包含 {len(student_ids)} 名学生。', 'success')
            return redirect(url_for('main.class_sessions'))

        except Exception as e:
            db.session.rollback()
            flash(f'创建课程失败：{str(e)}', 'danger')
            return render_template('add_class_session.html', form=form,
                                 teachers=teachers, students=students,
                                 classrooms=classrooms, subjects=subjects)

    return render_template('add_class_session.html', form=form,
                         teachers=teachers, students=students,
                         classrooms=classrooms, subjects=subjects)

@main_bp.route('/class_sessions')
@login_required
def class_sessions():
    """显示 ClassSession 列表"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)

    # 查询参数
    teacher_id = request.args.get('teacher_id', type=int)
    classroom_id = request.args.get('classroom_id', type=int)
    subject_id = request.args.get('subject_id', type=int)
    status = request.args.get('status')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    query = ClassSession.query.options(
        db.joinedload(ClassSession.teacher),
        db.joinedload(ClassSession.classroom),
        db.joinedload(ClassSession.subject),
        db.joinedload(ClassSession.students)
    )

    # 应用过滤器
    if teacher_id:
        query = query.filter(ClassSession.teacher_id == teacher_id)
    if classroom_id:
        query = query.filter(ClassSession.classroom_id == classroom_id)
    if subject_id:
        query = query.filter(ClassSession.subject_id == subject_id)
    if status:
        query = query.filter(ClassSession.status == status)
    if start_date:
        start_datetime = datetime.fromisoformat(start_date)
        query = query.filter(ClassSession.start_time >= start_datetime)
    if end_date:
        end_datetime = datetime.fromisoformat(end_date)
        query = query.filter(ClassSession.start_time <= end_datetime)

    # 分页
    sessions = query.order_by(ClassSession.start_time.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    # 获取过滤器选项
    teachers = Teacher.query.all()
    classrooms = Classroom.query.all()
    subjects = Subject.query.all()

    return render_template('class_sessions.html',
                         sessions=sessions,
                         teachers=teachers,
                         classrooms=classrooms,
                         subjects=subjects,
                         current_filters={
                             'teacher_id': teacher_id,
                             'classroom_id': classroom_id,
                             'subject_id': subject_id,
                             'status': status,
                             'start_date': start_date,
                             'end_date': end_date
                         })
