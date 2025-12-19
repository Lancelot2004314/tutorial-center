from extensions import db
from datetime import datetime
from sqlalchemy import CheckConstraint
from config import config_by_name

class Student(db.Model):
    __tablename__ = 'students'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    grade_level = db.Column(db.String(10))  # 标准化年级：小一-小六、中一-中六
    school = db.Column(db.String(100))
    contact = db.Column(db.String(100))

    # 年级字段约束
    __table_args__ = (
        CheckConstraint(
            "grade_level IN ('小一', '小二', '小三', '小四', '小五', '小六', '中一', '中二', '中三', '中四', '中五', '中六')",
            name='ck_students_grade_level'
        ),
    )
    
    # 课时额度管理字段 - 使用Numeric类型支持小数点精度
    total_quota = db.Column(db.Numeric(10, 2), default=0.00)  # 总课时额度
    used_quota = db.Column(db.Numeric(10, 2), default=0.00)   # 已使用课时
    quota_notes = db.Column(db.Text, nullable=True)  # 额度备注
    quota_updated_by = db.Column(db.String(100), nullable=True)  # 最后更新人
    quota_updated_at = db.Column(db.DateTime, nullable=True)     # 最后更新时间
    
    schedules = db.relationship('Schedule', back_populates='student', lazy=True)
    class_sessions = db.relationship('ClassSession', secondary='class_session_students', back_populates='students', lazy=True)
    student_sessions = db.relationship('ClassSessionStudent', back_populates='student', overlaps="class_sessions,students")
    
    @property
    def remaining_quota(self):
        """计算剩余课时"""
        return max(0.00, float(self.total_quota or 0.00) - float(self.used_quota or 0.00))
    
    @property
    def quota_status(self):
        """获取课时状态"""
        remaining = self.remaining_quota
        if remaining == 0.00:
            return 'exhausted'  # 已用完
        elif remaining <= 2.00:
            return 'low'        # 不足
        else:
            return 'sufficient' # 充足
    
    @property
    def quota_status_badge_class(self):
        """获取状态徽章CSS类"""
        status = self.quota_status
        if status == 'exhausted':
            return 'badge-danger'
        elif status == 'low':
            return 'badge-warning'
        else:
            return 'badge-success'
    
    def can_schedule_lesson(self, required_quota=1.0):
        """检查是否可以安排课程（支持指定所需课时数）"""
        return self.remaining_quota >= float(required_quota)
    
    def can_schedule_by_subject(self, schedule):
        """检查是否有足够课时安排指定课程"""
        required_quota = schedule.calculate_quota_consumption()
        return self.can_schedule_lesson(required_quota)
    
    def consume_quota(self, amount=1.0):
        """消耗课时额度（支持小数点课时）"""
        if self.remaining_quota >= amount:
            self.used_quota = round(float(self.used_quota or 0.00) + amount, 2)
            return True
        return False
    
    def consume_quota_by_schedule(self, schedule):
        """根据课程安排消耗对应的课时额度"""
        quota_consumption = schedule.calculate_quota_consumption()
        return self.consume_quota(quota_consumption)
    
    def refund_quota(self, amount=1.0):
        """退还课时额度（支持小数点课时）"""
        self.used_quota = round(max(0.00, float(self.used_quota or 0.00) - amount), 2)
    
    def refund_quota_by_schedule(self, schedule):
        """根据课程安排退还对应的课时额度"""
        quota_consumption = schedule.calculate_quota_consumption()
        self.refund_quota(quota_consumption)
    
    def update_quota(self, new_total, notes=None, updated_by=None):
        """更新课时额度"""
        self.total_quota = round(float(new_total), 2)
        if notes:
            self.quota_notes = notes
        if updated_by:
            self.quota_updated_by = updated_by
        self.quota_updated_at = datetime.now()
    
    def validate_grade_level(self):
        """验证年级是否为标准值"""
        if self.grade_level:
            # Get GRADE_LEVELS from config
            valid_grades = [choice[0] for choice in config_by_name['development'].GRADE_LEVELS]
            if self.grade_level not in valid_grades:
                raise ValueError(f'年级 "{self.grade_level}" 不是有效的标准值。有效值：{", ".join(valid_grades)}')

    def __repr__(self):
        return f'<Student {self.name} (年级: {self.grade_level}, 剩余课时: {self.remaining_quota})>'
