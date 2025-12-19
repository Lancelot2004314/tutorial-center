from extensions import db
from datetime import datetime, time, timedelta

# 多对多关联表
teacher_availability_subject = db.Table(
    'teacher_availability_subject',
    db.Column('availability_id', db.Integer, db.ForeignKey('teacher_availability.id'), primary_key=True),
    db.Column('subject_id', db.Integer, db.ForeignKey('subjects.id'), primary_key=True)
)

class TeacherAvailability(db.Model):
    __tablename__ = 'teacher_availability'
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('teachers.id'), nullable=False)
    
    # 新的设计：更清晰的可用性概念
    day_of_week = db.Column(db.Integer, nullable=False)  # 0=Monday, 1=Tuesday, etc.
    start_time = db.Column(db.Time, nullable=False)  # 每天开始时间，如 09:00
    end_time = db.Column(db.Time, nullable=False)    # 每天结束时间，如 18:00
    
    # 可用性状态：active（可用）, inactive（不可用）, partial（部分可用）
    status = db.Column(db.String(20), default='active')
    
    # 备注信息
    notes = db.Column(db.Text, nullable=True)
    
    # 创建和更新时间
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    teacher = db.relationship('Teacher', back_populates='availabilities')
    subjects = db.relationship('Subject', secondary=teacher_availability_subject, backref='availabilities')

    def __repr__(self):
        return f'<TeacherAvailability {self.teacher.name}: {self.get_day_name()} {self.start_time}-{self.end_time}>'
    
    def get_day_name(self):
        """获取星期几的中文名称"""
        days = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
        return days[self.day_of_week]
    
    def get_time_range_str(self):
        """获取时间范围的字符串表示"""
        return f"{self.start_time.strftime('%H:%M')} - {self.end_time.strftime('%H:%M')}"
    
    def is_available_at(self, check_time):
        """检查在指定时间是否可用"""
        if self.status != 'active':
            return False
        return self.start_time <= check_time <= self.end_time
    
    def get_available_hours(self):
        """获取可用小时数"""
        if self.status != 'active':
            return 0
        start_minutes = self.start_time.hour * 60 + self.start_time.minute
        end_minutes = self.end_time.hour * 60 + self.end_time.minute
        return (end_minutes - start_minutes) / 60
    
    @classmethod
    def get_teacher_weekly_availability(cls, teacher_id):
        """获取教师一周的可用性"""
        availabilities = cls.query.filter_by(teacher_id=teacher_id).all()
        weekly_availability = {}
        
        for day in range(7):
            day_availability = next((a for a in availabilities if a.day_of_week == day), None)
            weekly_availability[day] = day_availability
        
        return weekly_availability
    
    @classmethod
    def get_teacher_availability_for_date(cls, teacher_id, target_date):
        """获取教师在指定日期的可用性"""
        day_of_week = target_date.weekday()
        return cls.query.filter_by(teacher_id=teacher_id, day_of_week=day_of_week).first()
    
    @classmethod
    def check_teacher_available_for_schedule(cls, teacher_id, schedule_start, schedule_end):
        """检查教师是否可以在指定时间段安排课程"""
        # 检查每一天的可用性
        current_date = schedule_start.date()
        end_date = schedule_end.date()
        
        while current_date <= end_date:
            day_of_week = current_date.weekday()
            availability = cls.query.filter_by(teacher_id=teacher_id, day_of_week=day_of_week).first()
            
            if not availability or availability.status != 'active':
                return False, f"教师在第 {current_date.strftime('%Y-%m-%d')} ({availability.get_day_name() if availability else '未设置'}) 不可用"
            
            # 检查当天的时间段是否在可用时间内
            if current_date == schedule_start.date():
                if schedule_start.time() < availability.start_time:
                    return False, f"课程开始时间 {schedule_start.time().strftime('%H:%M')} 早于教师可用时间 {availability.start_time.strftime('%H:%M')}"
            
            if current_date == schedule_end.date():
                if schedule_end.time() > availability.end_time:
                    return False, f"课程结束时间 {schedule_end.time().strftime('%H:%M')} 晚于教师可用时间 {availability.end_time.strftime('%H:%M')}"
            
            current_date += timedelta(days=1)
        
        return True, "教师在该时间段可用"
