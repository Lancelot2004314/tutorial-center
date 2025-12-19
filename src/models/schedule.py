from extensions import db
from datetime import datetime, timedelta
from sqlalchemy.ext.hybrid import hybrid_property

class Schedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('teachers.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=True)
    classroom_id = db.Column(db.Integer, db.ForeignKey('classrooms.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)
    is_repeating = db.Column(db.Boolean, default=False)
    repeat_end_date = db.Column(db.Date, nullable=True)  # End date for repetition
    repeat_days = db.Column(db.String(20), nullable=True)  # Repeating weekdays, e.g., "0,2,4" for Mon, Wed, Fri
    parent_schedule_id = db.Column(db.Integer, db.ForeignKey('schedule.id'), nullable=True)  # Parent schedule ID for recurring instances
    status = db.Column(db.String(20), default='pending')  # Status: pending, completed, cancelled
    
    # Enhanced fields for better functionality
    priority = db.Column(db.Integer, default=1)  # 1=Low, 2=Medium, 3=High
    notes = db.Column(db.Text, nullable=True)  # Schedule notes
    max_students = db.Column(db.Integer, default=1)  # Max students (for group classes)
    fee = db.Column(db.Float, nullable=True)  # Fee for the schedule
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.String(100), nullable=True)  # Creator
    
    # Attendance tracking
    attendance_status = db.Column(db.String(20), default='unknown')  # unknown, present, absent, late
    attendance_notes = db.Column(db.Text, nullable=True)
    
    # Trial class marker
    is_trial = db.Column(db.Boolean, default=False)  # 是否为试听课
    
    # Add relationships with back_populates
    teacher = db.relationship('Teacher', back_populates='schedules')
    student = db.relationship('Student', back_populates='schedules')
    classroom = db.relationship('Classroom', back_populates='schedules')
    subject = db.relationship('Subject', back_populates='schedules')
    
    # Relationship for recurring schedules
    child_schedules = db.relationship('Schedule', 
        backref=db.backref('parent_schedule', remote_side=[id]),
        cascade='all, delete-orphan'
    )
    
    def __repr__(self):
        return f'<Schedule {self.id}: {self.subject.name if self.subject else "No Subject"} - {self.start_time}>'
    
    @hybrid_property
    def duration_minutes(self):
        """Returns the duration of the schedule in minutes"""
        if self.start_time and self.end_time:
            return int((self.end_time - self.start_time).total_seconds() / 60)
        return 0
    
    @property
    def duration_hours(self):
        """Returns the duration of the schedule in hours"""
        return round(self.duration_minutes / 60.0, 2)
    
    def calculate_quota_consumption(self):
        """计算该课程应消耗的课时数量"""
        if not self.subject:
            return 1.0  # 默认消耗1课时
        
        # 试听课通常不消耗课时配额
        if self.is_trial:
            return 0.0
        
        actual_hours = self.duration_hours
        return self.subject.calculate_quota_consumption(actual_hours)
    
    @property
    def quota_consumption_display(self):
        """显示课时消耗的友好格式"""
        consumption = self.calculate_quota_consumption()
        if consumption == int(consumption):
            return f"{int(consumption)}课时"
        else:
            return f"{consumption}课时"
    
    @property
    def grade_subject_display(self):
        """显示年级+科目的格式，例如：中三英文"""
        if not self.student or not self.subject:
            return self.subject.name if self.subject else "未知科目"
        
        grade_level = self.student.grade_level
        subject_name = self.subject.name
        
        # 去掉科目名称中的课时标识（如果有的话）
        if '(' in subject_name and '课时)' in subject_name:
            subject_name = subject_name.split('(')[0]
        
        if grade_level:
            return f"{grade_level}{subject_name}"
        else:
            return subject_name
    
    @property
    def status_display(self):
        """Returns the display string for the status"""
        status_map = {
            'pending': 'Pending',
            'completed': 'Completed', 
            'cancelled': 'Cancelled',
            'in_progress': 'In Progress'
        }
        return status_map.get(self.status, 'Unknown')
    
    @property
    def priority_display(self):
        """Returns the display string for the priority"""
        priority_map = {1: 'Low', 2: 'Medium', 3: 'High'}
        return priority_map.get(self.priority, 'Unknown')
    
    @property
    def attendance_display(self):
        """Returns the display string for the attendance status"""
        attendance_map = {
            'unknown': 'Unknown',
            'present': 'Present',
            'absent': 'Absent',
            'late': 'Late'
        }
        return attendance_map.get(self.attendance_status, 'Unknown')
    
    def is_conflict_with(self, other_schedule):
        """Checks if this schedule conflicts with another schedule"""
        if not other_schedule:
            return False
        
        # Time conflict check
        time_conflict = (self.start_time < other_schedule.end_time and 
                        self.end_time > other_schedule.start_time)
        
        if not time_conflict:
            return False
        
        # Resource conflict check
        return (self.teacher_id == other_schedule.teacher_id or
                self.classroom_id == other_schedule.classroom_id or
                (self.student_id and self.student_id == other_schedule.student_id))
    
    def get_next_occurrence(self, from_date=None):
        """Gets the next occurrence of a recurring schedule"""
        if not self.is_repeating or not self.repeat_days:
            return None
        
        if from_date is None:
            from_date = datetime.now().date()
        
        repeat_days = [int(d) for d in self.repeat_days.split(',')]
        
        # Find the next repeating date starting from the given date
        current_date = from_date
        for _ in range(14):  # Search for a maximum of 2 weeks
            if current_date.weekday() in repeat_days:
                if current_date > from_date:
                    next_start = datetime.combine(current_date, self.start_time.time())
                    next_end = datetime.combine(current_date, self.end_time.time())
                    return {'start': next_start, 'end': next_end}
            current_date += timedelta(days=1)
        
        return None
    
    def can_accommodate_student(self):
        """Checks if more students can be accommodated"""
        if not self.student_id:  # Schedule with no students
            return True
        
        # If it is a group class, check the current number of students
        current_students = 1 if self.student_id else 0
        return current_students < self.max_students
    
    @classmethod
    def get_schedules_for_week(cls, start_of_week, classroom_id=None, teacher_id=None):
        """Gets the schedule for a given week"""
        end_of_week = start_of_week + timedelta(days=7)
        
        query = cls.query.filter(
            cls.start_time >= start_of_week,
            cls.start_time < end_of_week
        )
        
        if classroom_id:
            query = query.filter(cls.classroom_id == classroom_id)
        if teacher_id:
            query = query.filter(cls.teacher_id == teacher_id)
        
        return query.order_by(cls.start_time).all()
    
    @classmethod
    def get_utilization_stats(cls, start_date, end_date):
        """Gets utilization statistics for a given time period"""
        schedules = cls.query.filter(
            cls.start_time >= start_date,
            cls.start_time <= end_date
        ).all()
        
        total_minutes = sum(schedule.duration_minutes for schedule in schedules)
        total_days = (end_date - start_date).days + 1
        
        # Assuming a 14-hour workday (7:00-21:00)
        available_minutes = total_days * 14 * 60
        
        return {
            'total_schedules': len(schedules),
            'total_minutes': total_minutes,
            'available_minutes': available_minutes,
            'utilization_rate': (total_minutes / available_minutes * 100) if available_minutes > 0 else 0
        }
