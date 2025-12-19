from extensions import db
from .teacher_availability import TeacherAvailability

class Teacher(db.Model):
    __tablename__ = 'teachers'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    
    # 联系信息
    phone = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(120), nullable=True)
    wechat = db.Column(db.String(50), nullable=True)
    
    # 专业信息
    specialties = db.Column(db.Text, nullable=True)  # 专长科目 (JSON格式存储)
    
    # 工作状态
    status = db.Column(db.String(20), default='active')  # active, inactive, on_leave
    start_date = db.Column(db.Date, nullable=True)  # 入职日期
    
    # 关系字段
    schedules = db.relationship('Schedule', back_populates='teacher', lazy=True)
    class_sessions = db.relationship('ClassSession', back_populates='teacher', lazy=True)
    availabilities = db.relationship(
        'TeacherAvailability',
        back_populates='teacher',
        lazy=True,
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f'<Teacher {self.name}>'
    
    @property
    def specialties_list(self):
        """返回专长科目列表"""
        if self.specialties:
            import json
            try:
                return json.loads(self.specialties)
            except (json.JSONDecodeError, TypeError):
                return []
        return []
    
    @specialties_list.setter
    def specialties_list(self, value):
        """设置专长科目列表"""
        import json
        self.specialties = json.dumps(value) if value else None
    
    @property
    def status_display(self):
        """返回状态的中文显示"""
        status_map = {
            'active': '在职',
            'inactive': '离职',
            'on_leave': '请假'
        }
        return status_map.get(self.status, self.status)
    
    def get_weekly_availability(self):
        """获取教师一周的可用性"""
        return TeacherAvailability.get_teacher_weekly_availability(self.id)
    
    def get_total_available_hours(self):
        """获取教师一周的总可用小时数"""
        weekly_availability = self.get_weekly_availability()
        total_hours = 0
        
        for day_availability in weekly_availability.values():
            if day_availability and day_availability.status == 'active':
                total_hours += day_availability.get_available_hours()
        
        return total_hours
    
    def is_available_for_schedule(self, schedule_start, schedule_end):
        """检查教师是否可以在指定时间段安排课程"""
        return TeacherAvailability.check_teacher_available_for_schedule(
            self.id, schedule_start, schedule_end
        )
    
    def get_availability_for_date(self, target_date):
        """获取教师在指定日期的可用性"""
        return TeacherAvailability.get_teacher_availability_for_date(self.id, target_date)
