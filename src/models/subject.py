from extensions import db

class Subject(db.Model):
    __tablename__ = 'subjects'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True)  # e.g. Physics, Chemistry
    description = db.Column(db.Text)
    
    # 课时长度配置 - 支持不同年级/科目的灵活课时标准
    lesson_duration_hours = db.Column(db.Float, default=2.0)  # 默认2小时/课时（中学标准）
    trial_lesson_duration_hours = db.Column(db.Float, default=1.0)  # 试听课时长（默认1小时）
    grade_level = db.Column(db.String(20), nullable=True)     # 年级级别：'primary'（小学）, 'junior_secondary'（初中F1-F3）, 'senior_secondary'（高中F4-F6）
    
    # 兼容旧数据库的字段
    default_duration = db.Column(db.Integer, default=60)  # 默认课程时长（分钟）
    color = db.Column(db.String(7), nullable=True)  # 颜色代码
    
    schedules = db.relationship('Schedule', back_populates='subject', lazy=True)
    class_sessions = db.relationship('ClassSession', back_populates='subject', lazy=True)
    # availabilities 由TeacherAvailability通过backref自动获得

    def get_lesson_duration_hours(self, is_trial=False):
        """获取该科目的课时长度（小时）
        
        Args:
            is_trial: 是否为试听课
        """
        if is_trial:
            return self.trial_lesson_duration_hours if self.trial_lesson_duration_hours else 1.0
        
        if self.lesson_duration_hours:
            return self.lesson_duration_hours
        # 根据年级级别设置默认值
        if self.grade_level == 'primary':
            return 1.5  # 小学：1.5小时/课时
        elif self.grade_level == 'junior_secondary':  # F1-F3 初中
            return 1.5  # 初中：1.5小时/课时 (和小学相同)
        elif self.grade_level == 'senior_secondary':  # F4-F6 高中
            return 2.0  # 高中：2.0小时/课时
        else:
            return 2.0  # 默认：2.0小时/课时
    
    def get_trial_duration_hours(self):
        """获取试听课时长（小时）"""
        return self.trial_lesson_duration_hours if self.trial_lesson_duration_hours else 1.0
    
    def calculate_quota_consumption(self, actual_hours):
        """根据实际课程时长计算课时消耗"""
        lesson_duration = self.get_lesson_duration_hours()
        return round(actual_hours / lesson_duration, 2)  # 保留2位小数
    
    @property 
    def duration_display(self):
        """显示课时长度的友好格式"""
        hours = self.get_lesson_duration_hours()
        grade_display = self.get_grade_display()
        if hours == int(hours):
            return f"{int(hours)}小时/课时 ({grade_display})"
        else:
            return f"{hours}小时/课时 ({grade_display})"
    
    def get_grade_display(self):
        """获取年级的友好显示名称"""
        grade_map = {
            'primary': '小学',
            'junior_secondary': '初中F1-F3', 
            'senior_secondary': '高中F4-F6',
            'secondary': '中学'  # 向下兼容
        }
        return grade_map.get(self.grade_level, '未设置')

    def __repr__(self):
        return f'<Subject {self.name} ({self.duration_display})>'
