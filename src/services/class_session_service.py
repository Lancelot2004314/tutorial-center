from extensions import db
from models import ClassSession, ClassSessionStudent, Teacher, Student, Classroom, Subject, TeacherAvailability
from datetime import datetime, timedelta, time
from typing import List, Dict, Optional, Tuple
import logging
from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class VirtualClassSession:
    id: str
    teacher_id: int
    classroom_id: int
    subject_id: int
    start_time: datetime
    end_time: datetime
    is_repeating: bool
    repeat_days: str
    repeat_end_date: Optional[datetime.date]
    status: str
    priority: int
    notes: str
    max_students: int
    fee: float
    teacher: 'Teacher'
    classroom: 'Classroom'
    subject: 'Subject'
    students: List['Student']
    student_count: int

class ClassSessionService:
    """
    Service class for managing ClassSession operations with many-to-many student relationships.
    """

    @staticmethod
    def get_sessions_for_week(start_of_week, classroom_id=None, teacher_id=None, include_virtual=True):
        """
        Gets the sessions for a given week, with support for virtual instances of recurring sessions.
        """
        end_of_week = start_of_week + timedelta(days=7)
        sessions = []

        # Get non-repeating sessions
        query = ClassSession.query.options(
            joinedload(ClassSession.teacher),
            joinedload(ClassSession.classroom),
            joinedload(ClassSession.subject),
            joinedload(ClassSession.students)
        ).filter(
            ClassSession.is_repeating == False,
            ClassSession.start_time >= start_of_week,
            ClassSession.start_time < end_of_week
        )

        if classroom_id:
            query = query.filter(ClassSession.classroom_id == classroom_id)
        if teacher_id:
            query = query.filter(ClassSession.teacher_id == teacher_id)

        non_repeating = query.all()
        sessions.extend(non_repeating)

        if include_virtual:
            # Get repeating sessions and generate virtual instances
            repeating_query = ClassSession.query.options(
                joinedload(ClassSession.teacher),
                joinedload(ClassSession.classroom),
                joinedload(ClassSession.subject),
                joinedload(ClassSession.students)
            ).filter(
                ClassSession.is_repeating == True,
                ClassSession.start_time < end_of_week,
                or_(ClassSession.repeat_end_date == None, ClassSession.repeat_end_date >= start_of_week.date())
            )

            if classroom_id:
                repeating_query = repeating_query.filter(ClassSession.classroom_id == classroom_id)
            if teacher_id:
                repeating_query = repeating_query.filter(ClassSession.teacher_id == teacher_id)

            repeating_sessions = repeating_query.all()

            for session in repeating_sessions:
                if session.repeat_days:
                    virtual_instances = ClassSessionService._generate_virtual_instances(
                        session, start_of_week, end_of_week
                    )
                    sessions.extend(virtual_instances)

        return sorted(sessions, key=lambda x: x.start_time)

    @staticmethod
    def _generate_virtual_instances(session, start_of_week, end_of_week):
        """Generates virtual instances of a recurring session"""
        virtual_sessions = []
        repeat_days = [int(d) for d in session.repeat_days.split(',')]

        for day_offset in range(7):
            current_day = start_of_week + timedelta(days=day_offset)

            if current_day.weekday() in repeat_days:
                # Check if within the repetition range
                if current_day.date() < session.start_time.date():
                    continue
                if session.repeat_end_date and current_day.date() > session.repeat_end_date:
                    continue

                new_start_time = datetime.combine(current_day.date(), session.start_time.time())
                new_end_time = datetime.combine(current_day.date(), session.end_time.time())

                # Create a virtual session instance
                virtual_session = VirtualClassSession(
                    id=f"virtual_{session.id}_{current_day.strftime('%Y%m%d')}",
                    teacher_id=session.teacher_id,
                    classroom_id=session.classroom_id,
                    subject_id=session.subject_id,
                    start_time=new_start_time,
                    end_time=new_end_time,
                    is_repeating=session.is_repeating,
                    repeat_days=session.repeat_days,
                    repeat_end_date=session.repeat_end_date,
                    status=session.status,
                    priority=session.priority,
                    notes=session.notes,
                    max_students=session.max_students,
                    fee=session.fee,
                    teacher=session.teacher,
                    classroom=session.classroom,
                    subject=session.subject,
                    students=session.students,
                    student_count=len(session.students)
                )

                virtual_sessions.append(virtual_session)

        return virtual_sessions

    @staticmethod
    def check_comprehensive_conflict(teacher_id, classroom_id, start_time, end_time,
                                   session_id=None, check_availability=True):
        """
        Comprehensive conflict check for ClassSession, including teacher availability and classroom capacity.
        Note: Student conflicts are checked separately via the association table.
        """
        conflicts = []

        # Build a single, efficient query for all conflicts
        conflict_query = ClassSession.query.options(
            joinedload(ClassSession.teacher),
            joinedload(ClassSession.classroom)
        ).filter(
            ClassSession.end_time > start_time,
            ClassSession.start_time < end_time,
            ClassSession.is_repeating == False  # Only check against concrete instances
        )

        if session_id:
            conflict_query = conflict_query.filter(ClassSession.id != session_id)

        # Add conditions for teacher and classroom
        conflict_conditions = []
        if teacher_id:
            conflict_conditions.append(ClassSession.teacher_id == teacher_id)
        if classroom_id:
            conflict_conditions.append(ClassSession.classroom_id == classroom_id)

        if conflict_conditions:
            conflict_query = conflict_query.filter(or_(*conflict_conditions))

        all_conflicts = conflict_query.all()

        for conflict in all_conflicts:
            if teacher_id and conflict.teacher_id == teacher_id:
                teacher_name = conflict.teacher.name if conflict.teacher else f"Teacher ID {conflict.teacher_id}"
                conflicts.append({
                    'type': 'teacher',
                    'message': f"Teacher {teacher_name} has a conflict at {conflict.start_time.strftime('%Y-%m-%d %H:%M')}",
                    'session': conflict
                })
            if classroom_id and conflict.classroom_id == classroom_id:
                classroom_name = conflict.classroom.name if conflict.classroom else f"Classroom ID {conflict.classroom_id}"
                conflicts.append({
                    'type': 'classroom',
                    'message': f"Classroom {classroom_name} is occupied at {conflict.start_time.strftime('%Y-%m-%d %H:%M')}",
                    'session': conflict
                })

        # Check teacher availability
        if teacher_id and check_availability:
            availability_conflict = ClassSessionService._check_teacher_availability(
                teacher_id, start_time, end_time
            )
            if availability_conflict:
                conflicts.append(availability_conflict)

        # Check classroom capacity (considering all enrolled students)
        if classroom_id:
            capacity_conflict = ClassSessionService._check_classroom_capacity(
                classroom_id, start_time, end_time, session_id
            )
            if capacity_conflict:
                conflicts.append(capacity_conflict)

        return conflicts

    @staticmethod
    def check_student_conflicts(student_ids, start_time, end_time, session_id=None):
        """
        Check for student conflicts - students cannot be in multiple sessions at the same time.
        """
        if not student_ids:
            return []

        conflicts = []

        # Query sessions that conflict with the given time slot
        conflicting_sessions = ClassSession.query.options(
            joinedload(ClassSession.students),
            joinedload(ClassSession.subject)
        ).filter(
            ClassSession.end_time > start_time,
            ClassSession.start_time < end_time,
            ClassSession.is_repeating == False
        )

        if session_id:
            conflicting_sessions = conflicting_sessions.filter(ClassSession.id != session_id)

        conflicting_sessions = conflicting_sessions.all()

        for session in conflicting_sessions:
            session_student_ids = [s.id for s in session.students]

            for student_id in student_ids:
                if student_id in session_student_ids:
                    student = Student.query.get(student_id)
                    student_name = student.name if student else f"Student ID {student_id}"
                    subject_name = session.subject.name if session.subject else "Unknown Subject"

                    conflicts.append({
                        'type': 'student',
                        'student_id': student_id,
                        'message': f"Student {student_name} has a conflict with {subject_name} at {session.start_time.strftime('%Y-%m-%d %H:%M')}",
                        'session': session
                    })

        return conflicts

    @staticmethod
    def _check_teacher_availability(teacher_id, start_time, end_time):
        """Checks if a teacher is available at a given time"""
        # Use the new availability check method
        is_available, message = TeacherAvailability.check_teacher_available_for_schedule(
            teacher_id, start_time, end_time
        )

        if not is_available:
            teacher = db.session.get(Teacher, teacher_id)
            return {
                'type': 'availability',
                'message': message,
                'session': None
            }

        return None

    @staticmethod
    def _check_classroom_capacity(classroom_id, start_time, end_time, exclude_session_id=None):
        """Checks if classroom has available capacity at a given time"""
        try:
            classroom = db.session.get(Classroom, classroom_id)
            if not classroom:
                return {
                    'type': 'capacity',
                    'message': f"Classroom with ID {classroom_id} not found",
                    'session': None
                }

            # Calculate time in minutes from midnight
            weekday = start_time.weekday()
            start_minute = start_time.hour * 60 + start_time.minute
            end_minute = end_time.hour * 60 + end_time.minute

            # Get effective capacity
            effective_capacity = classroom.get_effective_capacity(weekday, start_minute, end_minute)

            # Get current occupied count (considering all students in sessions)
            occupied_count = ClassSessionService._get_classroom_occupied_count(
                classroom_id, start_time, end_time, exclude_session_id
            )

            if occupied_count >= effective_capacity:
                remaining_slots = max(0, effective_capacity - occupied_count)
                return {
                    'type': 'capacity',
                    'message': f"Classroom {classroom.name} has no available capacity at this time. Capacity: {effective_capacity}, Occupied: {occupied_count}, Remaining: {remaining_slots}",
                    'session': None
                }

            return None

        except Exception as e:
            logger.error(f"Error checking classroom capacity: {str(e)}")
            return {
                'type': 'capacity',
                'message': f"Error checking classroom capacity: {str(e)}",
                'session': None
            }

    @staticmethod
    def _get_classroom_occupied_count(classroom_id, start_time, end_time, exclude_session_id=None):
        """Get the total number of students occupying a classroom at a given time"""
        query = ClassSession.query.filter(
            ClassSession.classroom_id == classroom_id,
            ClassSession.end_time > start_time,
            ClassSession.start_time < end_time,
            ClassSession.is_repeating == False
        )

        if exclude_session_id:
            query = query.filter(ClassSession.id != exclude_session_id)

        sessions = query.all()
        total_students = sum(len(session.students) for session in sessions)
        return total_students

    @staticmethod
    def create_session_with_students(session_data, student_ids):
        """
        Create a new ClassSession with associated students.
        """
        try:
            # Create the session
            new_session = ClassSession(**session_data)
            db.session.add(new_session)
            db.session.flush()  # Get the session ID

            # Add students
            for student_id in student_ids:
                session_student = ClassSessionStudent(
                    session_id=new_session.id,
                    student_id=student_id
                )
                db.session.add(session_student)

            db.session.commit()
            return new_session, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error creating session with students: {str(e)}")
            return None, str(e)

    @staticmethod
    def update_session_students(session_id, student_ids):
        """
        Update the students associated with a session.
        """
        try:
            # Remove existing associations
            ClassSessionStudent.query.filter_by(session_id=session_id).delete()

            # Add new associations
            for student_id in student_ids:
                session_student = ClassSessionStudent(
                    session_id=session_id,
                    student_id=student_id
                )
                db.session.add(session_student)

            db.session.commit()
            return True, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error updating session students: {str(e)}")
            return False, str(e)

    @staticmethod
    def get_session_analytics(start_date, end_date, group_by='day'):
        """
        Provides detailed analytics on session data for the dashboard.
        """
        sessions = ClassSession.query.filter(
            ClassSession.start_time >= start_date,
            ClassSession.start_time <= end_date
        ).options(
            joinedload(ClassSession.teacher),
            joinedload(ClassSession.student),
            joinedload(ClassSession.classroom),
            joinedload(ClassSession.subject),
            joinedload(ClassSession.students)
        ).all()

        total_sessions = len(sessions)
        total_hours = sum(
            (s.end_time - s.start_time).total_seconds() / 3600 for s in sessions
        )

        # Initialize dictionaries for different groupings
        by_teacher = {}
        by_classroom = {}
        by_subject = {}
        by_status = {}

        # Timeline data structure based on group_by
        if group_by == 'day':
            timeline_format = '%Y-%m-%d'
        elif group_by == 'week':
            timeline_format = '%Y-%U'
        elif group_by == 'month':
            timeline_format = '%Y-%m'
        else:
            timeline_format = '%Y-%m-%d'

        timeline = {}

        for s in sessions:
            # Group by teacher
            teacher_name = s.teacher.name if s.teacher else '未分配教师'
            by_teacher.setdefault(teacher_name, {'count': 0, 'hours': 0})
            by_teacher[teacher_name]['count'] += 1
            by_teacher[teacher_name]['hours'] += (s.end_time - s.start_time).total_seconds() / 3600

            # Group by classroom
            classroom_name = s.classroom.name if s.classroom else '未分配教室'
            by_classroom.setdefault(classroom_name, {'count': 0, 'hours': 0})
            by_classroom[classroom_name]['count'] += 1
            by_classroom[classroom_name]['hours'] += (s.end_time - s.start_time).total_seconds() / 3600

            # Group by subject
            subject_name = s.subject.name if s.subject else '未分配科目'
            by_subject.setdefault(subject_name, {'count': 0})
            by_subject[subject_name]['count'] += 1

            # Group by status
            status = s.status if s.status else '未知'
            by_status.setdefault(status, 0)
            by_status[status] += 1

            # Populate timeline data
            key = s.start_time.strftime(timeline_format)
            timeline.setdefault(key, {'count': 0, 'hours': 0})
            timeline[key]['count'] += 1
            timeline[key]['hours'] += (s.end_time - s.start_time).total_seconds() / 3600

        # Sort timeline by date
        sorted_timeline = dict(sorted(timeline.items()))

        return {
            'total_sessions': total_sessions,
            'total_hours': total_hours,
            'by_teacher': by_teacher,
            'by_classroom': by_classroom,
            'by_subject': by_subject,
            'timeline': sorted_timeline,
            'by_status': by_status
        }
