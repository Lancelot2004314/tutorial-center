"""
学员付费统计和分析路由
"""
from flask import Blueprint, render_template, request, jsonify
from sqlalchemy import func, extract, and_, or_, case
from datetime import datetime, timedelta
import calendar

from models.student_enrollment import StudentEnrollment, PaymentRecord, SubjectPricing
from models.student import Student
from extensions import db

payment_analytics_bp = Blueprint('payment_analytics', __name__, url_prefix='/payment-analytics')

@payment_analytics_bp.route('/')
def analytics_page():
    """付费分析主页面"""
    try:
        # 基础统计数据
        stats = get_basic_stats()
        
        return render_template('payment_analytics.html', stats=stats)
        
    except Exception as e:
        return render_template('error.html', error=f'加载页面失败: {str(e)}')

@payment_analytics_bp.route('/api/basic-stats')
def api_basic_stats():
    """获取基础统计数据"""
    try:
        stats = get_basic_stats()
        return jsonify({'success': True, 'stats': stats})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

def get_basic_stats():
    """获取基础统计数据"""
    # 学员报名统计
    total_enrollments = StudentEnrollment.query.filter_by(is_active=True).count()
    
    # 按月份统计报名数量
    monthly_enrollments = db.session.query(
        StudentEnrollment.enrollment_month,
        func.count(StudentEnrollment.id).label('count')
    ).filter_by(is_active=True).group_by(
        StudentEnrollment.enrollment_month
    ).all()
    
    # 按来源统计
    source_stats = db.session.query(
        StudentEnrollment.source,
        func.count(StudentEnrollment.id).label('count')
    ).filter_by(is_active=True).group_by(
        StudentEnrollment.source
    ).all()
    
    # 按跟进状态统计
    follow_up_stats = db.session.query(
        StudentEnrollment.follow_up_status,
        func.count(StudentEnrollment.id).label('count')
    ).filter_by(is_active=True).group_by(
        StudentEnrollment.follow_up_status
    ).all()
    
    # 科目报名统计
    subject_enrollments = {}
    enrollments = StudentEnrollment.query.filter_by(is_active=True).all()
    for enrollment in enrollments:
        if enrollment.enrolled_subjects:
            subjects = [s.strip() for s in enrollment.enrolled_subjects.split(',')]
            for subject in subjects:
                if subject:
                    subject_enrollments[subject] = subject_enrollments.get(subject, 0) + 1
    
    # 付费记录统计
    total_payments = PaymentRecord.query.count()
    total_amount_due = db.session.query(
        func.sum(PaymentRecord.amount_due)
    ).scalar() or 0
    total_amount_paid = db.session.query(
        func.sum(PaymentRecord.amount_paid)
    ).scalar() or 0
    
    return {
        'total_enrollments': total_enrollments,
        'total_payments': total_payments,
        'total_amount_due': float(total_amount_due),
        'total_amount_paid': float(total_amount_paid),
        'outstanding_amount': float(total_amount_due - total_amount_paid),
        'payment_rate': round((total_amount_paid / total_amount_due * 100) if total_amount_due > 0 else 0, 2),
        'monthly_enrollments': [{'month': m[0], 'count': m[1]} for m in monthly_enrollments],
        'source_distribution': [{'source': s[0].value if s[0] else '未知', 'count': s[1]} for s in source_stats],
        'follow_up_distribution': [{'status': s[0].value if s[0] else '未知', 'count': s[1]} for s in follow_up_stats],
        'subject_enrollments': [{'subject': k, 'count': v} for k, v in sorted(subject_enrollments.items(), key=lambda x: x[1], reverse=True)]
    }

@payment_analytics_bp.route('/api/enrollment-trend')
def api_enrollment_trend():
    """获取报名趋势数据"""
    try:
        # 获取最近12个月的报名趋势
        today = datetime.now()
        trend_data = []
        
        for i in range(12):
            # 计算月份
            target_date = today - timedelta(days=30 * i)
            month_str = target_date.strftime('%Y年%m月')
            
            # 查询该月的报名数量
            month_enrollments = StudentEnrollment.query.filter(
                and_(
                    StudentEnrollment.is_active == True,
                    StudentEnrollment.enrollment_month.like(f'%{target_date.month}月%')
                )
            ).count()
            
            trend_data.append({
                'month': month_str,
                'enrollments': month_enrollments
            })
        
        # 反转数据，最早的月份在前
        trend_data.reverse()
        
        return jsonify({'success': True, 'trend_data': trend_data})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@payment_analytics_bp.route('/api/subject-analysis')
def api_subject_analysis():
    """科目报名分析"""
    try:
        # 获取所有报名记录
        enrollments = StudentEnrollment.query.filter_by(is_active=True).all()
        
        subject_analysis = {}
        
        for enrollment in enrollments:
            if enrollment.enrolled_subjects:
                subjects = [s.strip() for s in enrollment.enrolled_subjects.split(',')]
                for subject in subjects:
                    if subject:
                        if subject not in subject_analysis:
                            subject_analysis[subject] = {
                                'total_enrollments': 0,
                                'by_grade': {},
                                'by_source': {},
                                'follow_up_status': {}
                            }
                        
                        subject_analysis[subject]['total_enrollments'] += 1
                        
                        # 按年级统计
                        grade = enrollment.grade_level or '未知'
                        subject_analysis[subject]['by_grade'][grade] = \
                            subject_analysis[subject]['by_grade'].get(grade, 0) + 1
                        
                        # 按来源统计
                        source = enrollment.source.value if enrollment.source else '未知'
                        subject_analysis[subject]['by_source'][source] = \
                            subject_analysis[subject]['by_source'].get(source, 0) + 1
                        
                        # 按跟进状态统计
                        status = enrollment.follow_up_status.value if enrollment.follow_up_status else '未知'
                        subject_analysis[subject]['follow_up_status'][status] = \
                            subject_analysis[subject]['follow_up_status'].get(status, 0) + 1
        
        # 转换为前端需要的格式
        result = []
        for subject, data in subject_analysis.items():
            result.append({
                'subject': subject,
                'total_enrollments': data['total_enrollments'],
                'grade_distribution': [{'grade': k, 'count': v} for k, v in data['by_grade'].items()],
                'source_distribution': [{'source': k, 'count': v} for k, v in data['by_source'].items()],
                'status_distribution': [{'status': k, 'count': v} for k, v in data['follow_up_status'].items()]
            })
        
        # 按报名数量排序
        result.sort(key=lambda x: x['total_enrollments'], reverse=True)
        
        return jsonify({'success': True, 'subject_analysis': result})
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@payment_analytics_bp.route('/api/follow-up-analysis')
def api_follow_up_analysis():
    """跟进情况分析"""
    try:
        # 需要跟进的学员
        pending_follow_up = StudentEnrollment.query.filter(
            and_(
                StudentEnrollment.is_active == True,
                or_(
                    StudentEnrollment.follow_up_status == 'INITIAL',
                    StudentEnrollment.follow_up_status == 'FOLLOW_UP',
                    StudentEnrollment.next_follow_up_date < datetime.now()
                )
            )
        ).all()
        
        # 试课统计
        trial_stats = {
            'scheduled': StudentEnrollment.query.filter_by(
                is_active=True, follow_up_status='TRIAL_SCHEDULED'
            ).count(),
            'completed': StudentEnrollment.query.filter_by(
                is_active=True, follow_up_status='TRIAL_COMPLETED'
            ).count(),
            'enrolled': StudentEnrollment.query.filter_by(
                is_active=True, follow_up_status='ENROLLED'
            ).count()
        }
        
        # 转化率计算
        total_trials = trial_stats['scheduled'] + trial_stats['completed']
        conversion_rate = round(
            (trial_stats['enrolled'] / total_trials * 100) if total_trials > 0 else 0, 2
        )
        
        # 按咨询师统计工作量
        counselor_stats = db.session.query(
            StudentEnrollment.assigned_counselor,
            func.count(StudentEnrollment.id).label('total_students'),
            func.sum(
                case(
                    (StudentEnrollment.follow_up_status == 'ENROLLED', 1),
                    else_=0
                )
            ).label('enrolled_students')
        ).filter_by(is_active=True).group_by(
            StudentEnrollment.assigned_counselor
        ).all()
        
        counselor_performance = []
        for counselor, total, enrolled in counselor_stats:
            if counselor:
                performance_rate = round((enrolled / total * 100) if total > 0 else 0, 2)
                counselor_performance.append({
                    'counselor': counselor,
                    'total_students': total,
                    'enrolled_students': enrolled or 0,
                    'performance_rate': performance_rate
                })
        
        return jsonify({
            'success': True,
            'follow_up_analysis': {
                'pending_follow_up_count': len(pending_follow_up),
                'trial_stats': trial_stats,
                'conversion_rate': conversion_rate,
                'counselor_performance': counselor_performance,
                'pending_students': [
                    {
                        'id': student.id,
                        'name': student.student_name,
                        'subjects': student.enrolled_subjects,
                        'contact': student.contact_info,
                        'status': student.follow_up_status.value if student.follow_up_status else '未知',
                        'next_follow_up': student.next_follow_up_date.isoformat() if student.next_follow_up_date else None
                    } for student in pending_follow_up[:20]  # 只返回前20个
                ]
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@payment_analytics_bp.route('/api/payment-analysis')
def api_payment_analysis():
    """付费情况分析"""
    try:
        # 基本付费统计
        payment_stats = get_basic_stats()
        
        # 按科目统计付费情况
        subject_payment_stats = db.session.query(
            PaymentRecord.subject_name,
            func.count(PaymentRecord.id).label('total_records'),
            func.sum(PaymentRecord.amount_due).label('total_due'),
            func.sum(PaymentRecord.amount_paid).label('total_paid')
        ).group_by(PaymentRecord.subject_name).all()
        
        subject_payments = []
        for subject, records, due, paid in subject_payment_stats:
            subject_payments.append({
                'subject': subject,
                'total_records': records,
                'total_due': float(due or 0),
                'total_paid': float(paid or 0),
                'outstanding': float((due or 0) - (paid or 0)),
                'payment_rate': round(((paid or 0) / (due or 0) * 100) if due and due > 0 else 0, 2)
            })
        
        # 按付费状态统计
        status_stats = db.session.query(
            PaymentRecord.payment_status,
            func.count(PaymentRecord.id).label('count'),
            func.sum(PaymentRecord.amount_due).label('total_due'),
            func.sum(PaymentRecord.amount_paid).label('total_paid')
        ).group_by(PaymentRecord.payment_status).all()
        
        payment_status_distribution = []
        for status, count, due, paid in status_stats:
            payment_status_distribution.append({
                'status': status.value if status else '未知',
                'count': count,
                'total_due': float(due or 0),
                'total_paid': float(paid or 0)
            })
        
        # 逾期付费分析
        overdue_payments = PaymentRecord.query.filter(
            and_(
                PaymentRecord.due_date < datetime.now(),
                PaymentRecord.payment_status.in_(['UNPAID', 'PARTIAL'])
            )
        ).all()
        
        overdue_analysis = {
            'count': len(overdue_payments),
            'total_overdue_amount': sum(p.outstanding_amount for p in overdue_payments),
            'average_overdue_days': 0
        }
        
        if overdue_payments:
            total_overdue_days = sum(
                (datetime.now() - p.due_date).days for p in overdue_payments if p.due_date
            )
            overdue_analysis['average_overdue_days'] = round(
                total_overdue_days / len(overdue_payments), 1
            )
        
        return jsonify({
            'success': True,
            'payment_analysis': {
                'basic_stats': payment_stats,
                'subject_payments': subject_payments,
                'status_distribution': payment_status_distribution,
                'overdue_analysis': overdue_analysis
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@payment_analytics_bp.route('/enrollment-management')
def enrollment_management():
    """学员报名管理页面"""
    try:
        # 获取最近的报名记录
        recent_enrollments = StudentEnrollment.query.filter_by(
            is_active=True
        ).order_by(StudentEnrollment.created_at.desc()).limit(50).all()
        
        return render_template('enrollment_management.html', 
                             enrollments=recent_enrollments)
        
    except Exception as e:
        return render_template('error.html', error=f'加载页面失败: {str(e)}')

@payment_analytics_bp.route('/api/enrollments')
def api_get_enrollments():
    """获取学员报名列表"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        search = request.args.get('search', '')
        status_filter = request.args.get('status', '')
        subject_filter = request.args.get('subject', '')
        
        query = StudentEnrollment.query.filter_by(is_active=True)
        
        if search:
            query = query.filter(or_(
                StudentEnrollment.student_name.contains(search),
                StudentEnrollment.school_name.contains(search),
                StudentEnrollment.contact_info.contains(search)
            ))
        
        if status_filter:
            query = query.filter(StudentEnrollment.follow_up_status == status_filter)
            
        if subject_filter:
            query = query.filter(StudentEnrollment.enrolled_subjects.contains(subject_filter))
        
        pagination = query.order_by(
            StudentEnrollment.created_at.desc()
        ).paginate(page=page, per_page=per_page, error_out=False)
        
        enrollments = [enrollment.to_dict() for enrollment in pagination.items]
        
        return jsonify({
            'success': True,
            'enrollments': enrollments,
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

@payment_analytics_bp.route('/api/enrollment/<int:enrollment_id>')
def api_get_enrollment(enrollment_id):
    """获取单个学员详情"""
    try:
        enrollment = StudentEnrollment.query.get_or_404(enrollment_id)
        return jsonify({
            'success': True,
            'enrollment': enrollment.to_dict()
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@payment_analytics_bp.route('/api/enrollment/<int:enrollment_id>/update', methods=['POST'])
def api_update_enrollment(enrollment_id):
    """更新学员信息"""
    try:
        enrollment = StudentEnrollment.query.get_or_404(enrollment_id)
        data = request.get_json()
        
        # 更新字段
        if 'student_name' in data:
            enrollment.student_name = data['student_name']
        if 'school_name' in data:
            enrollment.school_name = data['school_name']
        if 'grade_level' in data:
            enrollment.grade_level = data['grade_level']
        if 'enrolled_subjects' in data:
            enrollment.enrolled_subjects = data['enrolled_subjects']
        if 'contact_info' in data:
            enrollment.contact_info = data['contact_info']
        if 'enrollment_month' in data:
            enrollment.enrollment_month = data['enrollment_month']
        if 'notes' in data:
            enrollment.notes = data['notes']
        
        enrollment.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '学员信息更新成功',
            'enrollment': enrollment.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@payment_analytics_bp.route('/api/enrollment/<int:enrollment_id>/follow-up', methods=['POST'])
def api_update_follow_up(enrollment_id):
    """更新跟进状态"""
    try:
        enrollment = StudentEnrollment.query.get_or_404(enrollment_id)
        data = request.get_json()
        
        # 更新跟进信息
        if 'follow_up_status' in data:
            enrollment.follow_up_status = data['follow_up_status']
        if 'next_follow_up_date' in data and data['next_follow_up_date']:
            enrollment.next_follow_up_date = datetime.fromisoformat(data['next_follow_up_date'].replace('Z', '+00:00'))
        if 'assigned_counselor' in data:
            enrollment.assigned_counselor = data['assigned_counselor']
        if 'follow_up_details' in data:
            # 追加跟进记录而不是覆盖
            current_details = enrollment.follow_up_details or ''
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
            new_record = f"[{timestamp}] {data['follow_up_details']}"
            enrollment.follow_up_details = f"{current_details}\n{new_record}" if current_details else new_record
        
        enrollment.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': '跟进状态更新成功',
            'enrollment': enrollment.to_dict()
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})
