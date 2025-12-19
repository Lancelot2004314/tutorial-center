from extensions import db
from datetime import datetime, timedelta
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import relationship

class ClassSession(db.Model):
    """
    ClassSession represents a scheduled class session that can have multiple students.
    This replaces the old Schedule model for better many-to-many relationship modeling.
    """
    __tablename__ = 'class_sessions'

    id = db.Column(db.Integer, primary_key=True)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('teachers.id'), nullable=False)
    classroom_id = db.Column(db.Integer, db.ForeignKey('classrooms.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)
    is_repeating = db.Column(db.Boolean, default=False)
    repeat_end_date = db.Column(db.Date, nullable=True)  # End date for repetition
    repeat_days = db.Column(db.String(20), nullable=True)  # Repeating weekdays, e.g., "0,2,4" for Mon, Wed, Fri
    parent_session_id = db.Column(db.Integer, db.ForeignKey('class_sessions.id'), nullable=True)  # Parent session ID for recurring instances
    status = db.Column(db.String(20), default='pending')  # Status: pending, completed, cancelled

    # Enhanced fields for better functionality
    priority = db.Column(db.Integer, default=1)  # 1=Low, 2=Medium, 3=High
    notes = db.Column(db.Text, nullable=True)  # Session notes
    max_students = db.Column(db.Integer, default=20)  # Max students for this session
    fee = db.Column(db.Float, nullable=True)  # Fee for the session
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.String(100), nullable=True)  # Creator

    # Attendance tracking (aggregated from students)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    teacher = db.relationship('Teacher', back_populates='class_sessions')
    classroom = db.relationship('Classroom', back_populates='class_sessions')
    subject = db.relationship('Subject', back_populates='class_sessions')

    # Many-to-many relationship with students
    students = db.relationship('Student', secondary='class_session_students', back_populates='class_sessions')

    # Additional relationship to access session_students records directly
    session_students = db.relationship('ClassSessionStudent', back_populates='session', overlaps="students,class_sessions", cascade='all, delete-orphan')

    # Relationship for recurring sessions
    child_sessions = db.relationship('ClassSession',
        backref=db.backref('parent_session', remote_side=[id]),
        cascade='all, delete-orphan'
    )

    # Unique constraint to prevent duplicate sessions
    __table_args__ = (
        db.UniqueConstraint('teacher_id', 'classroom_id', 'start_time', 'end_time', name='unique_session_time_slot'),
    )

    def __repr__(self):
        return f'<ClassSession {self.id}: {self.subject.name if self.subject else "No Subject"} - {self.start_time}>'

    @hybrid_property
    def duration_minutes(self):
        """Returns the duration of the session in minutes"""
        if self.start_time and self.end_time:
            return int((self.end_time - self.start_time).total_seconds() / 60)
        return 0

    @property
    def duration_hours(self):
        """Returns the duration of the session in hours"""
        return round(self.duration_minutes / 60.0, 2)

    def calculate_quota_consumption(self):
        """计算该课程应消耗的课时数量"""
        if not self.subject:
            return 1.0  # 默认消耗1课时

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
    def student_count(self):
        """Returns the current number of students in this session"""
        return len(self.students)

    @property
    def available_slots(self):
        """Returns the number of available slots"""
        return max(0, self.max_students - self.student_count)

    def can_add_student(self):
        """Checks if more students can be added to this session"""
        return self.student_count < self.max_students

    def is_conflict_with(self, other_session):
        """Checks if this session conflicts with another session"""
        if not other_session:
            return False

        # Time conflict check
        time_conflict = (self.start_time < other_session.end_time and
                        self.end_time > other_session.start_time)

        if not time_conflict:
            return False

        # Resource conflict check (teacher or classroom)
        return (self.teacher_id == other_session.teacher_id or
                self.classroom_id == other_session.classroom_id)

    def get_next_occurrence(self, from_date=None):
        """Gets the next occurrence of a recurring session"""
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

    @classmethod
    def get_sessions_for_week(cls, start_of_week, classroom_id=None, teacher_id=None):
        """Gets the sessions for a given week"""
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
        sessions = cls.query.filter(
            cls.start_time >= start_date,
            cls.start_time <= end_date
        ).all()

        total_minutes = sum(session.duration_minutes for session in sessions)
        total_days = (end_date - start_date).days + 1

        # Assuming a 14-hour workday (7:00-21:00)
        available_minutes = total_days * 14 * 60

        return {
            'total_sessions': len(sessions),
            'total_minutes': total_minutes,
            'available_minutes': available_minutes,
            'utilization_rate': (total_minutes / available_minutes * 100) if available_minutes > 0 else 0
        }


class ClassSessionStudent(db.Model):
    """
    Association table for many-to-many relationship between ClassSession and Student.
    Includes attendance tracking for each student in each session.
    """
    __tablename__ = 'class_session_students'

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('class_sessions.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=False)

    # Attendance tracking per student
    attendance_status = db.Column(db.String(20), default='unknown')  # unknown, present, absent, late
    attendance_notes = db.Column(db.Text, nullable=True)
    attendance_marked_at = db.Column(db.DateTime, nullable=True)
    attendance_marked_by = db.Column(db.String(100), nullable=True)

    # Fee tracking per student
    fee_charged = db.Column(db.Float, nullable=True)
    fee_paid = db.Column(db.Boolean, default=False)
    fee_payment_date = db.Column(db.DateTime, nullable=True)

    # Quota consumption tracking
    quota_consumed = db.Column(db.Float, nullable=True)  # Actual quota consumed for this student

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    session = db.relationship('ClassSession', back_populates='session_students', overlaps="students,class_sessions")
    student = db.relationship('Student', back_populates='student_sessions', overlaps="class_sessions,students")

    # Unique constraint to prevent duplicate enrollments
    __table_args__ = (
        db.UniqueConstraint('session_id', 'student_id', name='unique_session_student'),
    )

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

    def mark_attendance(self, status, notes=None, marked_by=None):
        """Marks attendance for this student in this session"""
        self.attendance_status = status
        if notes:
            self.attendance_notes = notes
        self.attendance_marked_at = datetime.utcnow()
        if marked_by:
            self.attendance_marked_by = marked_by

    def consume_student_quota(self):
        """Consumes quota for this student based on session duration"""
        if self.quota_consumed is None:
            session_quota = self.session.calculate_quota_consumption()
            if self.student.consume_quota(session_quota):
                self.quota_consumed = session_quota
                return True
        return False

    def refund_student_quota(self):
        """Refunds quota for this student"""
        if self.quota_consumed and self.quota_consumed > 0:
            self.student.refund_quota(self.quota_consumed)
            refunded = self.quota_consumed
            self.quota_consumed = 0
            return refunded
        return 0
