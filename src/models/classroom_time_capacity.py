from extensions import db
from datetime import datetime

class ClassroomTimeCapacity(db.Model):
    """
    教室时段容量覆盖表
    用于精细化管理不同时间段的并行容量限制
    """
    __tablename__ = 'classroom_time_capacity'

    id = db.Column(db.Integer, primary_key=True)
    classroom_id = db.Column(db.Integer, db.ForeignKey('classrooms.id'), nullable=False)
    weekday = db.Column(db.Integer, nullable=False)  # 0-6 (Monday-Sunday)
    start_minute = db.Column(db.Integer, nullable=False)  # 从午夜开始的分钟数
    end_minute = db.Column(db.Integer, nullable=False)  # 从午夜开始的分钟数
    capacity = db.Column(db.Integer, nullable=False)  # 该时段的并行容量

    # 关系
    classroom = db.relationship('Classroom', backref=db.backref('time_capacities', lazy=True, cascade='all, delete-orphan'))

    # 时间戳
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 约束：确保同一教室的同一weekday的时段不重叠
    __table_args__ = (
        db.Index('idx_classroom_weekday_time', 'classroom_id', 'weekday', 'start_minute', 'end_minute'),
        db.CheckConstraint('weekday >= 0 AND weekday <= 6', name='check_weekday_range'),
        db.CheckConstraint('start_minute >= 0 AND start_minute < 1440', name='check_start_minute_range'),
        db.CheckConstraint('end_minute > start_minute AND end_minute <= 1440', name='check_end_minute_range'),
        db.CheckConstraint('capacity > 0', name='check_capacity_positive'),
    )

    def __repr__(self):
        return f'<ClassroomTimeCapacity classroom={self.classroom_id} weekday={self.weekday} {self.start_minute}-{self.end_minute} capacity={self.capacity}>'

    @staticmethod
    def time_to_minutes(time_obj):
        """将time对象转换为从午夜开始的分钟数"""
        return time_obj.hour * 60 + time_obj.minute

    @staticmethod
    def minutes_to_time(minutes):
        """将分钟数转换为time对象"""
        hours = minutes // 60
        mins = minutes % 60
        return f"{hours:02d}:{mins:02d}"

    @property
    def start_time_display(self):
        """返回开始时间的字符串表示"""
        return self.minutes_to_time(self.start_minute)

    @property
    def end_time_display(self):
        """返回结束时间的字符串表示"""
        return self.minutes_to_time(self.end_minute)

    @property
    def weekday_display(self):
        """返回星期的中文显示"""
        weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
        return weekdays[self.weekday]

    def overlaps_with(self, other):
        """检查与另一个时段容量是否重叠"""
        if self.classroom_id != other.classroom_id or self.weekday != other.weekday:
            return False
        return not (self.end_minute <= other.start_minute or self.start_minute >= other.end_minute)

    @classmethod
    def find_overlapping_capacities(cls, classroom_id, weekday, start_minute, end_minute):
        """查找与给定时段重叠的容量配置"""
        return cls.query.filter(
            cls.classroom_id == classroom_id,
            cls.weekday == weekday,
            cls.start_minute < end_minute,
            cls.end_minute > start_minute
        ).all()

    @classmethod
    def validate_no_overlap(cls, classroom_id, weekday, start_minute, end_minute, exclude_id=None):
        """验证新时段配置不会与其他配置重叠"""
        query = cls.query.filter(
            cls.classroom_id == classroom_id,
            cls.weekday == weekday,
            cls.start_minute < end_minute,
            cls.end_minute > start_minute
        )
        if exclude_id:
            query = query.filter(cls.id != exclude_id)

        overlapping = query.first()
        if overlapping:
            return False, f"与现有时段 {overlapping.start_time_display}-{overlapping.end_time_display} 重叠"
        return True, None
