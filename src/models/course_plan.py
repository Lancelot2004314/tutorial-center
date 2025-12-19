"""
课程计划管理模型 - 基于Excel排课表数据结构
"""
from extensions import db
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, Float, Boolean, ForeignKey
from sqlalchemy.orm import relationship

class CoursePlan(db.Model):
    """课程计划表 - 对应Excel中的排课计划"""
    __tablename__ = 'course_plans'
    
    id = Column(Integer, primary_key=True)
    
    # 基本信息 (对应Excel列)
    grade_range = Column(String(50), nullable=False, comment='年级范围: 小一至小六, 中一至中三等')
    subject_name = Column(String(100), nullable=False, comment='科目名称')
    weekdays = Column(String(100), nullable=False, comment='上课星期: 週一至週五, 週六至週日')
    time_slots = Column(Text, nullable=False, comment='时间段: 4:00-5:30;6:00-7:30')
    teachers = Column(Text, nullable=False, comment='授课教师: Edward:週二至週五\\n新老師:週一')
    
    # 课程设置
    weekly_frequency = Column(Integer, nullable=False, comment='每周课次')
    duration_per_class = Column(String(20), nullable=False, comment='每节课时长: 1.5hr, 2hr')
    classroom_code = Column(String(10), nullable=False, comment='使用课室: D, E等')
    class_size = Column(Integer, nullable=False, comment='班级人数')
    
    # 系统字段
    is_active = Column(Boolean, default=True, comment='是否启用')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = Column(String(100), comment='创建者')
    
    # 外键关联
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=True)
    
    # 关联关系
    subject = relationship('Subject', backref='course_plans')
    
    def __repr__(self):
        return f'<CoursePlan {self.grade_range} - {self.subject_name}>'
    
    def to_dict(self):
        """转换为字典格式"""
        return {
            'id': self.id,
            'grade_range': self.grade_range,
            'subject_name': self.subject_name,
            'weekdays': self.weekdays,
            'time_slots': self.time_slots,
            'teachers': self.teachers,
            'weekly_frequency': self.weekly_frequency,
            'duration_per_class': self.duration_per_class,
            'classroom_code': self.classroom_code,
            'class_size': self.class_size,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

class ScheduleTemplate(db.Model):
    """排课模板 - 用于快速生成课程表"""
    __tablename__ = 'schedule_templates'
    
    id = Column(Integer, primary_key=True)
    template_name = Column(String(100), nullable=False, comment='模板名称: 秋季计划, 春季计划等')
    description = Column(Text, comment='模板描述')
    
    # 模板配置
    semester_start = Column(DateTime, comment='学期开始时间')
    semester_end = Column(DateTime, comment='学期结束时间')
    total_weeks = Column(Integer, comment='总周数')
    
    # 系统字段
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<ScheduleTemplate {self.template_name}>'

class CourseScheduleGenerated(db.Model):
    """基于课程计划生成的具体课程表"""
    __tablename__ = 'course_schedules_generated'
    
    id = Column(Integer, primary_key=True)
    
    # 关联课程计划
    course_plan_id = Column(Integer, ForeignKey('course_plans.id'), nullable=False)
    template_id = Column(Integer, ForeignKey('schedule_templates.id'), nullable=True)
    
    # 具体课程信息
    class_date = Column(DateTime, nullable=False, comment='上课日期')
    start_time = Column(String(20), nullable=False, comment='开始时间 HH:MM')
    end_time = Column(String(20), nullable=False, comment='结束时间 HH:MM')
    actual_teacher = Column(String(100), comment='实际授课教师')
    actual_classroom = Column(String(10), comment='实际使用教室')
    
    # 状态管理
    status = Column(String(20), default='scheduled', comment='状态: scheduled, completed, cancelled')
    attendance_count = Column(Integer, default=0, comment='实际出席人数')
    notes = Column(Text, comment='备注')
    
    # 系统字段
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # 关联关系
    course_plan = relationship('CoursePlan', backref='generated_schedules')
    template = relationship('ScheduleTemplate', backref='generated_schedules')
    
    def __repr__(self):
        return f'<CourseScheduleGenerated {self.class_date} {self.start_time}-{self.end_time}>'
