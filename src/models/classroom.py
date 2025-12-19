from extensions import db

class Classroom(db.Model):
    __tablename__ = 'classrooms'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    
    # Physical attributes
    capacity = db.Column(db.Integer, nullable=True)  # Maximum number of students
    default_capacity = db.Column(db.Integer, default=5, nullable=False)  # Default parallel capacity
    location = db.Column(db.String(200), nullable=True)  # Floor, building, etc.
    area = db.Column(db.Float, nullable=True)  # Area in square meters
    
    # Equipment and facilities
    equipment = db.Column(db.Text, nullable=True)  # JSON string of equipment list
    has_projector = db.Column(db.Boolean, default=False)
    has_whiteboard = db.Column(db.Boolean, default=True)
    has_computer = db.Column(db.Boolean, default=False)
    has_air_conditioning = db.Column(db.Boolean, default=True)
    
    # Status and availability
    status = db.Column(db.String(20), default='active')  # active, maintenance, inactive
    notes = db.Column(db.Text, nullable=True)  # Additional notes
    
    # Relationships
    schedules = db.relationship('Schedule', back_populates='classroom', lazy=True)
    class_sessions = db.relationship('ClassSession', back_populates='classroom', lazy=True)
    
    def __repr__(self):
        return f'<Classroom {self.name}>'
    
    @property
    def equipment_list(self):
        """返回設備列表"""
        if self.equipment:
            import json
            try:
                return json.loads(self.equipment)
            except (json.JSONDecodeError, TypeError):
                return []
        return []
    
    @equipment_list.setter
    def equipment_list(self, value):
        """設置設備列表"""
        import json
        self.equipment = json.dumps(value) if value else None
    
    @property
    def status_display(self):
        """返回狀態的中文顯示"""
        status_map = {
            'active': '正常使用',
            'maintenance': '維修中',
            'inactive': '停用'
        }
        return status_map.get(self.status, '未知')
    
    @property
    def utilization_today(self):
        """計算今日使用率"""
        from datetime import datetime, date
        
        today = date.today()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())
        
        # 計算今日課程總時長（分鐘）
        # Import Schedule model directly to avoid circular import issues
        try:
            from models.schedule import Schedule
            schedules = Schedule.query.filter(
                Schedule.classroom_id == self.id,
                Schedule.start_time >= today_start,
                Schedule.start_time <= today_end
            ).all()
            
            total_minutes = 0
            for schedule in schedules:
                duration = (schedule.end_time - schedule.start_time).total_seconds() / 60
                total_minutes += duration
            
            # 假設工作時間為 7:00-21:00 (14小時 = 840分鐘)
            work_minutes = 14 * 60
            utilization = (total_minutes / work_minutes) * 100 if work_minutes > 0 else 0
            
            return min(utilization, 100)  # 最大100%
        except ImportError:
            # If import fails, return 0 to avoid breaking the template
            return 0
    
    def is_available_at(self, start_time, end_time, exclude_schedule_id=None):
        """檢查指定時間段是否可用"""
        try:
            from models.schedule import Schedule
            query = Schedule.query.filter(
                Schedule.classroom_id == self.id,
                Schedule.end_time > start_time,
                Schedule.start_time < end_time
            )

            if exclude_schedule_id:
                query = query.filter(Schedule.id != exclude_schedule_id)

            return query.first() is None
        except ImportError:
            # If import fails, assume available to avoid breaking functionality
            return True

    def get_effective_capacity(self, weekday, start_minute, end_minute):
        """
        获取指定时间段的有效容量
        优先查覆盖配置，否则返回默认容量
        """
        try:
            from models.classroom_time_capacity import ClassroomTimeCapacity

            # 查找与该时间段重叠的容量覆盖配置
            overlapping_capacities = ClassroomTimeCapacity.query.filter(
                ClassroomTimeCapacity.classroom_id == self.id,
                ClassroomTimeCapacity.weekday == weekday,
                ClassroomTimeCapacity.start_minute < end_minute,
                ClassroomTimeCapacity.end_minute > start_minute
            ).order_by(ClassroomTimeCapacity.start_minute).all()

            if overlapping_capacities:
                # 如果有多个重叠配置，取第一个（按开始时间排序）
                return overlapping_capacities[0].capacity

            # 没有覆盖配置，返回默认容量
            return self.default_capacity

        except ImportError:
            # 如果导入失败，返回默认容量
            return self.default_capacity

    def get_current_occupied_count(self, start_time, end_time, exclude_schedule_id=None):
        """
        获取指定时间段的当前占用人数
        """
        try:
            from models.schedule import Schedule
            query = Schedule.query.filter(
                Schedule.classroom_id == self.id,
                Schedule.end_time > start_time,
                Schedule.start_time < end_time
            )

            if exclude_schedule_id:
                query = query.filter(Schedule.id != exclude_schedule_id)

            return query.count()

        except ImportError:
            return 0

    def get_available_slots(self, weekday, start_minute, end_minute):
        """
        获取指定时间段的可用名额数
        """
        effective_capacity = self.get_effective_capacity(weekday, start_minute, end_minute)
        # 注意：这里需要传入datetime对象来计算当前占用
        # 实际使用时需要调用方提供具体的时间
        return effective_capacity  # 返回总容量，具体占用需要实时计算
