"""
学员报名和付费管理模型 - 基于Excel学员报读资料数据结构
"""
from extensions import db
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, Float, Boolean, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum

class EnrollmentSource(enum.Enum):
    """报名来源枚举"""
    ONLINE = "线上报名"
    REFERRAL = "朋友推荐"
    BRANCH_ASSIST = "深圳校区协助"
    DIRECT = "直接来访"
    OTHER = "其他"

class FollowUpStatus(enum.Enum):
    """跟进状态枚举"""
    INITIAL = "初次联系"
    TRIAL_SCHEDULED = "试课安排"
    TRIAL_COMPLETED = "试课完成"
    ENROLLED = "正式报名"
    FOLLOW_UP = "持续跟进"
    INACTIVE = "暂停跟进"

class PaymentStatus(enum.Enum):
    """付费状态枚举"""
    UNPAID = "未付费"
    PARTIAL = "部分付费"
    PAID = "已付费"
    OVERDUE = "逾期未付"
    REFUNDED = "已退费"

class StudentEnrollment(db.Model):
    """学员报名记录表"""
    __tablename__ = 'student_enrollments'
    
    id = Column(Integer, primary_key=True)
    
    # 基本信息 (对应Excel列)
    sequence_number = Column(String(20), comment='序号')
    enrollment_month = Column(String(10), comment='报名月份')
    source = Column(Enum(EnrollmentSource), comment='来源')
    student_name = Column(String(100), nullable=False, comment='学生姓名')
    school_name = Column(String(200), comment='学校名称')
    grade_level = Column(String(50), comment='年级')
    enrolled_subjects = Column(Text, comment='报名科目，多个用逗号分隔')
    contact_info = Column(String(200), comment='联系方式')
    notes = Column(Text, comment='备注')
    follow_up_channel = Column(String(100), comment='跟进渠道')
    follow_up_details = Column(Text, comment='跟进情况详细描述')
    
    # 跟进管理
    follow_up_status = Column(Enum(FollowUpStatus), default=FollowUpStatus.INITIAL)
    next_follow_up_date = Column(DateTime, comment='下次跟进时间')
    assigned_counselor = Column(String(100), comment='负责咨询师')
    
    # 试课信息
    trial_scheduled_date = Column(DateTime, comment='试课安排时间')
    trial_completed_date = Column(DateTime, comment='试课完成时间')
    trial_feedback = Column(Text, comment='试课反馈')
    trial_result = Column(String(50), comment='试课结果: 满意, 一般, 不满意')
    
    # 关联学生表
    student_id = Column(Integer, ForeignKey('students.id'), nullable=True)
    
    # 系统字段
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = Column(String(100))
    
    # 关联关系
    student = relationship('Student', backref='enrollments')
    payment_records = relationship('PaymentRecord', back_populates='enrollment')
    
    def __repr__(self):
        return f'<StudentEnrollment {self.student_name} - {self.enrolled_subjects}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'sequence_number': self.sequence_number,
            'enrollment_month': self.enrollment_month,
            'source': self.source.value if self.source else None,
            'student_name': self.student_name,
            'school_name': self.school_name,
            'grade_level': self.grade_level,
            'enrolled_subjects': self.enrolled_subjects,
            'contact_info': self.contact_info,
            'notes': self.notes,
            'follow_up_status': self.follow_up_status.value if self.follow_up_status else None,
            'next_follow_up_date': self.next_follow_up_date.isoformat() if self.next_follow_up_date else None,
            'assigned_counselor': self.assigned_counselor,
            'trial_scheduled_date': self.trial_scheduled_date.isoformat() if self.trial_scheduled_date else None,
            'trial_completed_date': self.trial_completed_date.isoformat() if self.trial_completed_date else None,
            'trial_feedback': self.trial_feedback,
            'trial_result': self.trial_result,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class PaymentRecord(db.Model):
    """付费记录表"""
    __tablename__ = 'payment_records'
    
    id = Column(Integer, primary_key=True)
    
    # 关联报名记录
    enrollment_id = Column(Integer, ForeignKey('student_enrollments.id'), nullable=False)
    student_id = Column(Integer, ForeignKey('students.id'), nullable=False)
    
    # 付费信息
    subject_name = Column(String(100), nullable=False, comment='付费科目')
    payment_type = Column(String(50), comment='付费类型: 学费, 报名费, 教材费等')
    amount_due = Column(Float, nullable=False, comment='应付金额')
    amount_paid = Column(Float, default=0.0, comment='实付金额')
    payment_status = Column(Enum(PaymentStatus), default=PaymentStatus.UNPAID)
    
    # 付费时间管理
    due_date = Column(DateTime, comment='应付时间')
    payment_date = Column(DateTime, comment='实际付费时间')
    billing_period_start = Column(DateTime, comment='计费周期开始')
    billing_period_end = Column(DateTime, comment='计费周期结束')
    
    # 付费方式
    payment_method = Column(String(50), comment='付费方式: 现金, 银行转账, 微信支付等')
    transaction_reference = Column(String(200), comment='交易参考号')
    receipt_number = Column(String(100), comment='收据编号')
    
    # 备注和描述
    description = Column(Text, comment='费用描述')
    notes = Column(Text, comment='付费备注')
    
    # 系统字段
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = Column(String(100))
    
    # 关联关系
    enrollment = relationship('StudentEnrollment', back_populates='payment_records')
    student = relationship('Student', backref='payment_records')
    
    def __repr__(self):
        return f'<PaymentRecord {self.subject_name} - {self.amount_paid}/{self.amount_due}>'
    
    @property
    def outstanding_amount(self):
        """未付金额"""
        return self.amount_due - self.amount_paid
    
    @property
    def is_fully_paid(self):
        """是否已全额付费"""
        return self.amount_paid >= self.amount_due
    
    def to_dict(self):
        return {
            'id': self.id,
            'enrollment_id': self.enrollment_id,
            'student_id': self.student_id,
            'subject_name': self.subject_name,
            'payment_type': self.payment_type,
            'amount_due': self.amount_due,
            'amount_paid': self.amount_paid,
            'outstanding_amount': self.outstanding_amount,
            'payment_status': self.payment_status.value if self.payment_status else None,
            'due_date': self.due_date.isoformat() if self.due_date else None,
            'payment_date': self.payment_date.isoformat() if self.payment_date else None,
            'payment_method': self.payment_method,
            'receipt_number': self.receipt_number,
            'description': self.description,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class SubjectPricing(db.Model):
    """科目定价表"""
    __tablename__ = 'subject_pricing'
    
    id = Column(Integer, primary_key=True)
    
    # 定价维度
    subject_name = Column(String(100), nullable=False, comment='科目名称')
    grade_range = Column(String(50), nullable=False, comment='适用年级范围')
    class_type = Column(String(50), comment='班级类型: 一对一, 小班, 大班')
    
    # 价格设置
    price_per_hour = Column(Float, comment='每小时价格')
    price_per_session = Column(Float, comment='每节课价格')
    package_price = Column(Float, comment='套餐价格')
    package_sessions = Column(Integer, comment='套餐课时数')
    
    # 优惠设置
    early_bird_discount = Column(Float, default=0.0, comment='早鸟优惠折扣')
    bulk_discount = Column(Float, default=0.0, comment='批量报名折扣')
    
    # 有效期
    effective_date = Column(DateTime, nullable=False, comment='生效日期')
    expiry_date = Column(DateTime, comment='失效日期')
    
    # 系统字段
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<SubjectPricing {self.subject_name} - {self.grade_range}>'
    
    def calculate_total_cost(self, sessions=1, apply_discounts=True):
        """计算总费用"""
        if self.package_sessions and sessions >= self.package_sessions:
            # 使用套餐价格
            base_cost = (sessions // self.package_sessions) * self.package_price
            remaining_sessions = sessions % self.package_sessions
            if remaining_sessions > 0:
                base_cost += remaining_sessions * (self.price_per_session or 0)
        else:
            # 使用单节课价格
            base_cost = sessions * (self.price_per_session or 0)
        
        if apply_discounts:
            # 应用折扣
            if sessions >= 10:  # 批量报名条件
                base_cost *= (1 - self.bulk_discount)
            # 可以添加更多折扣逻辑
        
        return base_cost
